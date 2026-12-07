#!/bin/bash
nmap -sn -PE -PS22,80,443,445,8080 -PA80,443 -PU53,123,161 -T2 --max-retries 2 --reason 10.10.10.0/24
