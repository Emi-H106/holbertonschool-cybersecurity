local http = require "http"
local shortport = require "shortport"
local stdnse = require "stdnse"

description = [[
Modified from the built-in http-title.nse. The original only reports the
page <title>. This version surfaces the Talvi management console build tag,
read from the X-Talvi-Build response header, with the talvi-build meta tag
in the HTML as a fallback. The original script ignores both.
]]

---
-- @usage
-- nmap -sT -Pn -p 8080 --script ./1-modify_detect.nse talvi.example
--
-- @output
-- PORT     STATE SERVICE
-- 8080/tcp open  http
-- |_1-modify_detect: management console build tag: TALVI-MGMT-1.4
--
-- @xmloutput
-- <elem key="build_tag">TALVI-MGMT-1.4</elem>
-- <elem key="source">header</elem>

author = "name"
license = "Same as Nmap--See https://nmap.org/book/man-legal.html"
categories = {"discovery", "safe"}

-- Rule: run only on the management web console port.
portrule = shortport.port_or_service(8080, "http")

action = function(host, port)
  local resp = http.get(host, port, "/")
  if not resp or not resp.status then
    return nil
  end

  -- 1) Response header (the http library stores header names in lowercase)
  local tag = resp.header and resp.header["x-talvi-build"]
  local source = "header"

  -- 2) Fallback: <meta name="talvi-build" content="...">
  if not tag and resp.body then
    tag = resp.body:match('<meta%s+name="talvi%-build"%s+content="([^"]+)"')
    source = "meta"
  end

  if not tag then
    return nil
  end

  local out = stdnse.output_table()
  out.build_tag = tag
  out.source = source
  return out, "management console build tag: " .. tag
end
