#!/bin/bash
nmap -Pn -sS -sV --source-port 53 -f -p 3306 10.10.10.10
