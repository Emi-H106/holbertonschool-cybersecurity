#!/bin/bash
openssl s_client -connect 10.10.10.30:4650 -servername mail.berent.example -quiet
