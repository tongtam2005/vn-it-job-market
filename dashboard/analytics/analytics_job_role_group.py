"""Rule-based Vietnamese/English IT job role classification into distinct single roles."""
from __future__ import annotations

import re

import pandas as pd

# Distinct single-role rules ordered from most specific to broader titles.
ROLE_RULES: tuple[tuple[str, str], ...] = (
    ("Data Scientist", r"\b(?:data scientist|data science)\b"),
    ("Machine Learning Engineer", r"\b(?:machine learning|deep learning|mlops|ml engineer|computer vision|nlp)\b"),
    ("AI Engineer", r"\b(?:ai|llm|generative ai|gen ai|aiops|agi|robotics)\b"),
    ("Data Engineer", r"\b(?:data engineer|data engineering|big data|databricks|etl|data warehouse|data platform|analytics engineer|data mining)\b"),
    ("Data Analyst", r"\b(?:data analyst|data analytics|business intelligence|power bi|\bbi\b|master data|dữ liệu|du lieu)\b"),
    ("Security Engineer", r"\b(?:security|cyber|cybersecurity|pentest|pentester|penetration|\bsoc\b|infosec|an ninh thông tin|an ninh thong tin|an toàn thông tin|an toan thong tin|bảo mật|bao mat)\b"),
    ("DevOps Engineer", r"\b(?:devops|devsecops|sre|site reliability|platform engineer)\b"),
    ("Cloud Engineer", r"\b(?:cloud|aws|azure|gcp|kubernetes|terraform)\b"),
    ("Database Administrator", r"\b(?:dba|database administrator|database engineer)\b"),
    ("System Engineer", r"\b(?:sysadmin|system admin|system administrator|system engineer|systems engineer|infrastructure|network engineer|hạ tầng|ha tang|hệ thống|he thong|server)\b"),
    ("QA Engineer", r"\b(?:qa|qc|tester|testing|test engineer|automation test|manual test|quality assurance|quality engineer|sdet|kiểm thử|kiem thu)\b"),
    ("Mobile Developer", r"\b(?:mobile|ios|android|flutter|react native|swift)\b"),
    ("Fullstack Developer", r"(?:fullstack|full-stack|full stack)"),
    ("Frontend Developer", r"\b(?:frontend|front-end|front end|reactjs|react|angular|vue|vuejs|next\.?js|web ui|javascript developer|typescript developer)\b"),
    ("Backend Developer", r"\b(?:backend|back-end|back end|java|golang|\bgo\b|\.net|dotnet|c#|php|python developer|python engineer|node\.?js|nodejs|ruby|rails|laravel|spring|django|scala|rust|api developer|microservices)\b"),
    ("Bridge Engineer (BrSE)", r"\b(?:brse|bridge|comtor|it communicator|kỹ sư cầu nối|ky su cau noi)\b"),
    ("Business Analyst", r"\b(?:business analyst|\bba\b|phân tích nghiệp vụ|phan tich nghiep vu|system analyst|\bsa\b)\b"),
    ("Product Owner", r"\b(?:product owner|\bpo\b)\b"),
    ("Product Manager", r"\b(?:product manager)\b"),
    ("Project Manager", r"\b(?:project manager|project leader|project portfolio|\bpm\b|scrum master|delivery manager|program manager|engineering manager|head of engineering|it manager|quản lý dự án|quan ly du an)\b"),
    ("SAP Consultant", r"\b(?:sap|abap)\b"),
    ("ERP Consultant", r"\b(?:erp|odoo|salesforce|dynamics|netsuite|crm)\b"),
    ("Embedded Engineer", r"\b(?:embedded|firmware|iot|nhúng|nhung|autosar|fpga|asic|ic design|vlsi|hardware|phần cứng|phan cung|pcb|plc|rtos|c/c\+\+|c\+\+)\b"),
    ("Game Developer", r"\b(?:unity|unreal|game developer|game engineer|cocos)\b"),
    ("UI/UX Designer", r"\b(?:ui/ux|ux/ui|ui designer|ux designer|product designer|3d designer|game designer|graphic designer|artist)\b"),
    ("Solution Architect", r"\b(?:architect|kiến trúc|kien truc)\b"),
    ("Software Engineer", r"\b(?:software engineer|software developer|lập trình viên|lap trinh vien|phát triển phần mềm|phat trien phan mem|developer|programmer|kỹ sư phần mềm|ky su phan mem|product engineer)\b"),
    ("IT Support", r"\b(?:it support|helpdesk|service desk|technical support|application support|operations|operation specialist|vận hành|van hanh|it specialist|it executive|it officer)\b"),
)

_COMPILED_RULES = tuple((role, re.compile(pattern, re.IGNORECASE)) for role, pattern in ROLE_RULES)


def classify_job_role(title: str | None) -> str:
    """Classify a raw IT job title into a distinct single job role."""
    text = " ".join(str(title or "").split())
    if not text:
        return "Khác"
    for role, regex in _COMPILED_RULES:
        if regex.search(text):
            return role
    return "Khác"


def attach_job_role(jobs: pd.DataFrame) -> pd.DataFrame:
    """Return a shallow copy of jobs with a normalized 'job_role' column."""
    if jobs.empty:
        out = jobs.copy()
        out["job_role"] = pd.Series(dtype="object")
        return out
    out = jobs.copy()
    if "title" in out.columns:
        out["job_role"] = out["title"].map(classify_job_role)
    else:
        out["job_role"] = "Khác"
    return out
