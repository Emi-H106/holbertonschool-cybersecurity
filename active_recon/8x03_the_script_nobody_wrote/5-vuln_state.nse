local nmap = require "nmap"
local shortport = require "shortport"
local stdnse = require "stdnse"
local http = require "http"
local vulns = require "vulns"

description = [[
State-honest check for the Talvi HTTPS gateway. The gateway's version
string matches a published advisory, so a version-only match is reported
as LIKELY_VULN. Before claiming VULN, the script exercises the behaviour
the flaw would produce by sending a probe over the socket; the backported
gateway does not exhibit it, so the finding is cleared to LIKELY_VULN
rather than accused as VULN. EXPLOIT is never written.
]]

author = "Your Name"
license = "Same as Nmap--See https://nmap.org/book/man-legal.html"
categories = {"vuln", "safe"}

local ADVISORY_VERSION = "4.2.0"

portrule = shortport.port_or_service(8443, "https", "tcp", "open")

action = function(host, port)
  local report = vulns.Report:new(SCRIPT_NAME, host, port)
  local vuln = {
    title = "Version matches published advisory",
    state = vulns.STATE.NOT_VULN,
  }

  local resp = http.get(host, port, "/")
  if not resp or not resp.body then
    return nil
  end

  local version = resp.body:match("version:%s*([^\r\n]+)")
  local server  = resp.header and resp.header["server"]
  stdnse.debug1("gateway version: %s (server: %s)", version or "?", server or "?")

  local matches = (version and version:find(ADVISORY_VERSION, 1, true))
               or (server and server:find(ADVISORY_VERSION, 1, true))
  if not matches then
    return nil
  end

  vuln.state = vulns.STATE.LIKELY_VULN
  vuln.description = "Gateway reports version " .. ADVISORY_VERSION ..
                     ", which matches a published advisory."

  local socket = nmap.new_socket()
  socket:set_timeout(3000)
  local body = ""
  if socket:connect(host, port, "ssl") then
    socket:send("GET /vuln-check HTTP/1.0\r\nHost: talvi.example\r\n\r\n")
    while true do
      local ok, data = socket:receive()
      if not ok then break end
      body = body .. data
    end
    socket:close()
  end

  local vulnerable_behaviour =
       body:match("[Pp][Rr][Ii][Vv][Ii][Ll][Ee][Gg][Ee][Dd]")
    or body:match("accepted%-without%-auth")
    or body:match("[Dd][Ee][Bb][Uu][Gg]%-exposed")

  if vulnerable_behaviour then
    vuln.state = vulns.STATE.VULN
    vuln.check_results = "Behavioral probe returned the privileged response"
  else
    vuln.check_results =
      "Version matched but behavioral probe negative (backport suspected)"
  end

  local state_name = (vuln.state == vulns.STATE.VULN) and "VULN"
                  or (vuln.state == vulns.STATE.LIKELY_VULN) and "LIKELY_VULN"
                  or "NOT_VULN"
  nmap.registry.talvi = nmap.registry.talvi or {}
  nmap.registry.talvi[host.ip] = nmap.registry.talvi[host.ip] or {}
  nmap.registry.talvi[host.ip].gateway = {
    port = port.number,
    version = version,
    state = state_name,
  }

  return report:make_output(vuln)
end
