#!/bin/bash
nmap -Pn -sT -p 8443 -T2 --max-rate 1 10.10.10.20
