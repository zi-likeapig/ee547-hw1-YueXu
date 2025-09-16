# EE547 Homework 1: Docker, ArXiv API, Multi-Container Pipelines

**Name:** Yue Xu  
**USC Email:** yxu26506@usc.edu  

## Environment
- Windows 11 + WSL2 (Ubuntu 22.04)  
- Docker Desktop  
- Git Bash / WSL bash  
- Python 3.11 (via python:3.11-slim)  
- No external libraries beyond Python standard library  

## Problem 1: HTTP Data Fetcher
```bash
cd problem1
./build.sh
./run.sh test_urls.txt output/
```
Output: `responses.json`, `summary.json`, `errors.log`

## Problem 2: ArXiv Metadata Processor
```bash
cd problem2
./build.sh
./run.sh "cat:cs.LG" 5 output_ml/
```
Output: `papers.json`, `corpus_analysis.json`, `processing.log`  
Test with:  
```bash
./test.sh
```

## Problem 3: Multi-Container Pipeline
```bash
cd problem3
./test.sh
```
Output: `output/final_report.json`

## Notes on JSON Outputs

In the homework guidance, some required statistics were listed in the text but did not appear in the provided sample JSON outputs.  
In such cases, I followed the sample JSON instructionformat strictly, to ensure my final outputs match the given examples and remain consistent.
