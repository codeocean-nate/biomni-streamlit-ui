# hash:sha256:1a1ebf762a2a857abe12cdbcc91364fd5af6e265d5606667377e8f7d0593264f
ARG REGISTRY_HOST
FROM $REGISTRY_HOST/codeocean/py-r:python3.12.4-R4.3.3-JupyterLab4.2.4-RStudiorstudio-server-2024.04.2-764-ubuntu22.04

ARG DEBIAN_FRONTEND=noninteractive
ARG GIT_ASKPASS
COPY git-ask-pass /

ENV BIOMNI_LLM=claude-sonnet-4-5

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential=12.9ubuntu3 \
        fonts-dejavu-core=2.37-2build1 \
        libcairo2=1.16.0-5ubuntu2.1 \
        libffi-dev=3.4.2-4 \
        libfribidi0=1.0.8-2ubuntu3.1 \
        libgdk-pixbuf-2.0-0=2.42.8+dfsg-1ubuntu0.5 \
        libgomp1=12.3.0-1ubuntu1~22.04.3 \
        libharfbuzz0b=2.7.4-1ubuntu3.2 \
        libhdf5-dev=1.10.7+repack-4ubuntu2 \
        libpango-1.0-0=1.50.6+ds-2ubuntu1 \
        libpangocairo-1.0-0=1.50.6+ds-2ubuntu1 \
        libssl-dev=3.0.2-0ubuntu1.25 \
        libxml2=2.9.13+dfsg-1ubuntu0.12 \
        pandoc=2.9.2.1-3ubuntu2 \
        poppler-utils=22.02.0-2ubuntu0.13 \
        shared-mime-info=2.1-2 \
    && rm -rf /var/lib/apt/lists/*

RUN pip install -U --no-cache-dir \
    anndata==0.12.17 \
    biomni==0.0.8 \
    biopython==1.87 \
    gseapy==1.3.0 \
    langchain==1.3.11 \
    langchain-anthropic==1.4.7 \
    langchain-aws==1.6.0 \
    langchain-community==0.4.2 \
    langchain-core==1.4.8 \
    langchain-ollama==1.1.0 \
    langchain-openai==1.3.3 \
    langchain-text-splitters==1.1.2 \
    langgraph==1.2.6 \
    langgraph-checkpoint==4.1.1 \
    langgraph-prebuilt==1.1.0 \
    langgraph-sdk==0.4.2 \
    lifelines==0.30.3 \
    markdown==3.10.2 \
    matplotlib==3.11.0 \
    numpy==2.4.6 \
    openpyxl==3.1.5 \
    pandas==2.3.3 \
    pyarrow==24.0.0 \
    pydeseq2==0.5.4 \
    python-dotenv==1.2.2 \
    scanpy==1.12.1 \
    scikit-learn==1.9.0 \
    scipy==1.18.0 \
    seaborn==0.13.2 \
    statsmodels==0.14.6 \
    streamlit==1.58.0 \
    weasyprint==69.0
