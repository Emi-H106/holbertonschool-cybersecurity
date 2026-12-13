local nmap = require "nmap"
local shortport = require "shortport"
local stdnse = require "stdnse"
local vulns = require "vulns"

description = [[
Confirms an unauthenticated command interface in the Talvi bespoke
management service. Without sending AUTH, the script issues the read-only
VULN-CHECK probe and inspects the reply. If the service accepts the
privileged probe without authentication, the flaw is confirmed by
behaviour and reported as VULN. The probe executes nothing; the script
confirms presence and never exploits the interface.
]]

---
-- @usage
-- nmap -sT -Pn -p 9700 --script ./4-talvi_vuln.nse talvi.example
--
-- @output
-- PORT     STATE SERVICE
-- 9700/tcp open  talvi-mgmt
-- | 4-talvi_vuln:
-- |   VULNERABLE:
-- |   Talvi Management Service unauthenticated command interface
-- |     State: VULNERABLE (confirmed)
-- |_    Behavioral probe returned the privileged response

author = "name"
license = "Same as Nmap--See https://nmap.org/book/man-legal.html"
categories = {"vuln", "safe"}

portrule = shortport.port_or_service(9700, "talvi-mgmt", "tcp", "open")

action = function(host, port)
  -- Vulnerability table (mandatory fields: title, state)
  local vuln = {
    title = "Talvi Management Service unauthenticated command interface",
    state = vulns.STATE.NOT_VULN,          -- start NOT_VULN, prove by behaviour
    description = [[
The management service accepts a privileged VULN-CHECK probe without any
prior AUTH, exposing a privileged interface to unauthenticated clients.]],
    risk_factors = "Privileged interface reachable without authentication.",
  }
  local report = vulns.Report:new(SCRIPT_NAME, host, port)

  -- Talk to the service WITHOUT authenticating
  local socket = nmap.new_socket()
  socket:set_timeout(3000)
  if not socket:connect(host, port) then
    return report:make_output(vuln)
  end

  socket:receive_lines(1)              -- discard greeting banner
  socket:send("VULN-CHECK\r\n")        -- privileged probe, no AUTH sent

  local reply = ""
  for _ = 1, 5 do
    local ok, data = socket:receive_lines(1)
    if not ok then break end
    reply = reply .. data
    if reply:match("PRIVILEGED%-PROBE") then break end
  end

  socket:send("QUIT\r\n")
  socket:close()
  stdnse.debug1("VULN-CHECK reply: %s", reply)

  -- Behavioural confirmation: the privileged probe was accepted without AUTH
  if reply:match("accepted%-without%-auth") then
    vuln.state = vulns.STATE.VULN
    vuln.check_results = "Behavioral probe returned the privileged response"
  end

  -- Share the verdict through the registry (for Task 8 consolidation)
  nmap.registry.talvi = nmap.registry.talvi or {}
  nmap.registry.talvi[host.ip] = nmap.registry.talvi[host.ip] or {}
  nmap.registry.talvi[host.ip].vuln = {
    title = vuln.title,
    state = (vuln.state == vulns.STATE.VULN) and "VULN" or "NOT_VULN",
  }

  return report:make_output(vuln)
end
