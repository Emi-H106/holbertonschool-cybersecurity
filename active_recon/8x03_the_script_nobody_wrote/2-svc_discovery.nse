local nmap = require "nmap"
local shortport = require "shortport"
local stdnse = require "stdnse"

description = [[
Discovery probe for the Talvi bespoke management service. It opens a TCP
socket to the line-oriented protocol on port 9700, reads the one-line
greeting banner the server sends on connect, closes the session politely
with QUIT, and reports the banner as an identifying detail.
]]

---
-- @usage
-- nmap -sT -Pn -p 9700 --script ./2-svc_discovery.nse talvi.example
--
-- @output
-- PORT     STATE SERVICE
-- 9700/tcp open  unknown
-- | 2-svc_discovery:
-- |_  service banner: TALVI-MGMT ready
--
-- @xmloutput
-- <elem key="service banner">TALVI-MGMT ready</elem>

author = "name"
license = "Same as Nmap--See https://nmap.org/book/man-legal.html"
categories = {"discovery", "safe"}

-- Rule: run only against the bespoke management port.
portrule = shortport.port_or_service(9700, "talvi-mgmt", "tcp", "open")

action = function(host, port)
  local socket = nmap.new_socket()
  socket:set_timeout(5000)

  -- Connect to the service
  local status, err = socket:connect(host, port)
  if not status then
    stdnse.debug1("connect failed: %s", err)
    return nil
  end

  -- The server sends a one-line banner on connect
  local ok, data = socket:receive_lines(1)
  if not ok then
    stdnse.debug1("no banner received: %s", data)
    socket:close()
    return nil
  end

  -- End the session politely, then hang up
  socket:send("QUIT\r\n")
  socket:close()

  -- Keep only the first line, without the CR/LF characters
  local banner = data:match("^([^\r\n]*)")
  if not banner or banner == "" then
    return nil
  end

  local out = stdnse.output_table()
  out["service banner"] = banner
  return out
end
