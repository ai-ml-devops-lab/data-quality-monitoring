# Uses the official Python 3.11 slim image as the base image.
# The "slim" variant is smaller than the full Python image and is usually preferred
# for lightweight application containers.
FROM python:3.11-slim

# Sets Python runtime environment variables.
#
# PYTHONDONTWRITEBYTECODE=1:
# Prevents Python from writing .pyc bytecode files.
# This keeps the container filesystem cleaner.
#
# PYTHONUNBUFFERED=1:
# Forces Python to write logs directly to stdout/stderr without buffering.
# This is useful in containers because logs appear immediately in Docker/Kubernetes logs.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# Sets the working directory inside the container.
# All following COPY, RUN and CMD instructions are executed relative to /app.
WORKDIR /app

# Copies the project metadata and README into the container.
# pyproject.toml is required because the package is installed with pip.
# README.md may be required because it is referenced in pyproject.toml as the project readme.
COPY pyproject.toml README.md ./

# Copies the application source code into the container.
# This should contain the Python package, for example:
#   src/data_quality_monitoring/
COPY src ./src

# Copies example data files into the container.
# These are used by the default CMD below.
COPY examples ./examples

# Upgrades pip and installs the current project into the Python environment.
#
# python -m pip install --upgrade pip:
# Ensures a recent pip version is available.
#
# pip install --no-cache-dir .:
# Installs the package from the current directory.
# --no-cache-dir avoids storing pip's download/build cache in the image,
# which helps keep the final Docker image smaller.
RUN python -m pip install --upgrade pip && pip install --no-cache-dir .

# Defines the default command that runs when the container starts.
#
# This executes the CLI command installed via pyproject.toml:
#   dq-check = "data_quality_monitoring.cli:app"
#
# It compares the example reference dataset with the example current dataset.
CMD ["dq-check", "examples/reference.csv", "examples/current.csv"]