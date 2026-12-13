local nmap = require "nmap"
local shortport = require "shortport"
local stdnse = require "stdnse"

description = [[
Version detection for the Talvi bespoke management service. The built-in
-sV probes cannot name this line-oriented protocol. This script reads the
greeting banner, sends the read-only VERSION command, parses the PRODUCT
and VERSION lines of the reply, and records them as the port's service info.
]]

---
-- @usage
-- nmap -sT -Pn -p 9700 --script ./3-talvi_version.nse talvi.example
--
-- @output
-- PORT     STATE SERVICE
-- 9700/tcp open  talvi-mgmt
-- | 3-talvi_version:
-- |_  Talvi Management Service 2.1.7

author = "name"
license = "Same as Nmap--See https://nmap.org/book/man-legal.html"
categories = {"version", "safe"}

-- Version-appropriate rule
portrule = shortport.version_port_or_service(9700, "talvi-mgmt", "tcp", "open")

action = function(host, port)
  local socket = nmap.new_socket()
  socket:set_timeout(3000)

  local status, err = socket:connect(host, port)
  if not status then
    stdnse.debug1("connect failed: %s", err)
    return nil
  end

  -- 1) Read and discard the greeting banner ("TALVI-MGMT ready")
  socket:receive_lines(1)

  -- 2) Ask for the version
  socket:send("VERSION\r\n")

  -- 3) Collect reply lines until the VERSION line has arrived
  local reply = ""
  for _ = 1, 5 do
    local ok, data = socket:receive_lines(1)
    if not ok then
      break
    end
    reply = reply .. data
    if reply:match("VERSION%s+[^\r\n]+") then
      break
    end
  end

  socket:send("QUIT\r\n")
  socket:close()

  stdnse.debug1("VERSION reply: %s", reply)

  -- 4) Parse "PRODUCT <name>" and "VERSION <number>" lines
  local product = reply:match("PRODUCT%s+([^\r\n]+)")
  local version = reply:match("VERSION%s+([^\r\n]+)")
  if not product or not version then
    return nil
  end

  -- 5) Tell Nmap the real service name (replaces the wrong "board-roar")
  port.version.name = "talvi-mgmt"
  port.version.product = product
  port.version.version = version
  nmap.set_port_version(host, port, "hardmatched")
  
  -- 6) Share the finding through the Nmap registry for later consolidation
  nmap.registry.talvi = nmap.registry.talvi or {}
  nmap.registry.talvi[host.ip] = nmap.registry.talvi[host.ip] or {}
  nmap.registry.talvi[host.ip].version = {
    port = port.number,
    product = product,
    version = version,
  }
  
  return stdnse.format_output(true, { product .. " " .. version })
end
