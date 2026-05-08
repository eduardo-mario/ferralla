from setuptools import setup, find_packages

setup(
    name="ferralla",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "pydantic>=2.0",
        "click>=8.0",
        "jinja2>=3.0",
        "openpyxl>=3.0",
    ],
    entry_points={
        "console_scripts": [
            "ferralla=ferralla.cli:cli",
        ],
    },
    python_requires=">=3.9",
)
