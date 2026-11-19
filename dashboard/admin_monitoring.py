"""Entry point for the administrator Data Quality page."""


def data_quality():
    from quality_page import data_quality as render_quality
    render_quality()
