#!/bin/bash
nmap -Pn -sV --version-intensity 9 -p 22,80 -T2 10.10.10.10
