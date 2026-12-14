"""Reuse SDK clients (not stores), with SDK-managed credentials and error eviction."""
from functools import lru_cache
import time
from core.core_render_request_cache import record

AUTH_ERRORS = {"ExpiredToken", "ExpiredTokenException", "RequestExpired", "UnauthorizedSSOTokenError",
               "NoCredentialsError", "PartialCredentialsError", "TokenRetrievalError"}


def credential_failure(error):
    return (type(error).__name__ in AUTH_ERRORS or
            getattr(error, "response", {}).get("Error", {}).get("Code") in AUTH_ERRORS)


@lru_cache(maxsize=16)
def _sdk_client(service, region):
    import boto3
    from botocore.config import Config
    return boto3.Session(region_name=region).client(service, region_name=region,
        config=Config(connect_timeout=5, read_timeout=10, retries={"max_attempts": 2, "mode": "standard"}, tcp_keepalive=True))


def reset_clients():
    _sdk_client.cache_clear()


def _credential_notice(service, failed):
    # UI-only flag. CLI callers do not depend on Streamlit.
    try:
        import streamlit as st
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        if get_script_run_ctx(suppress_warning=True) is not None:
            services = set(st.session_state.get("_aws_failed_services", []))
            if failed:
                services.add(service)
            else:
                services.discard(service)
            st.session_state._aws_failed_services = sorted(services)
            if services:
                st.session_state._aws_reconnect_required = True
            else:
                st.session_state.pop("_aws_reconnect_required", None)
    except (ImportError, AttributeError, RuntimeError):
        pass


def _failure(error, service):
    if credential_failure(error):
        reset_clients()
        _credential_notice(service, True)


class Client:
    def __init__(self, service, region):
        self.service, self.region = service, region

    def __getattr__(self, name):
        if name in ("meta", "exceptions"):
            return getattr(_sdk_client(self.service, self.region), name)
        def call(*args, **kwargs):
            started = time.perf_counter()
            error = None
            try:
                result = getattr(_sdk_client(self.service, self.region), name)(*args, **kwargs)
                if name != "get_paginator":
                    _credential_notice(self.service, False)
                return Paginator(self.service, name=args[0], paginator=result) if name == "get_paginator" else result
            except Exception as exc:
                error = exc
                _failure(exc, self.service)
                raise
            finally:
                if name != "get_paginator":
                    record(f"aws.{self.service}.{name}", time.perf_counter() - started, error)
        return call


class Paginator:
    def __init__(self, service, name, paginator):
        self.service, self.name, self.paginator = service, name, paginator

    def paginate(self, **kwargs):
        try:
            iterator = iter(self.paginator.paginate(**kwargs))
        except Exception as error:
            _failure(error, self.service)
            record(f"aws.{self.service}.{self.name}", 0, error)
            raise
        while True:
            started = time.perf_counter()
            try:
                page = next(iterator)
            except StopIteration:
                return
            except Exception as error:
                _failure(error, self.service)
                record(f"aws.{self.service}.{self.name}", time.perf_counter() - started, error)
                raise
            record(f"aws.{self.service}.{self.name}", time.perf_counter() - started)
            _credential_notice(self.service, False)
            yield page


@lru_cache(maxsize=16)
def get_client(service, region="ap-southeast-1"):
    return Client(service, region)
