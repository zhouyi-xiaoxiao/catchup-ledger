from setuptools import find_packages, setup

setup(
    name="catchup-ledger",
    version="0.1.0",
    description="A local-first follow-up and waiting-on-others ledger",
    package_dir={"": "src"},
    packages=find_packages("src"),
    python_requires=">=3.9",
    entry_points={"console_scripts": ["catchup-ledger=catchup_ledger.cli:main"]},
)
