local nmap = require "nmap"
local shortport = require "shortport"
local stdnse = require "stdnse"
local http = require "http"
local vulns = require "vulns"

description = [[
State-honest check for the Talvi HTTPS gateway. The gateway's version
string matches a published advisory, so a version-only match is reported
as LIKELY_VULN. Before claiming VULN, the script exercises the behaviour
the flaw would produce; the backported gateway does not exhibit it, so the
finding is cleared to LIKELY_VULN rather than accused as VULN. EXPLOIT is
never written.
]]

---
-- @usage
-- nmap -sT -Pn -p 8443 --script ./5-vuln_state.nse talvi.example
--
-- @output
-- PORT     STATE SERVICE
-- 8443/tcp open  https
-- | 5-vuln_state:
-- |   VULNERABLE:
-- |   Version matches published advisory
-- |     State: LIKELY VULNERABLE
-- |_    Version matched but behavioral probe negative (backport suspected)

author = "Your Name"
license = "Same as Nmap--See https://nmap.org/book/man-legal.html"
categories = {"vuln", "safe"}

-- The advisory affects this version of the gateway
local ADVISORY_VERSION = "4.2.0"

portrule = shortport.port_or_service(8443, "https", "tcp", "open")

action = function(host, port)
  local report = vulns.Report:new(SCRIPT_NAME, host, port)
  local vuln = {
    title = "Version matches published advisory",
    state = vulns.STATE.NOT_VULN,
  }

  -- 1) Read the version (over TLS, so http.get on the https port)
  local resp = http.get(host, port, "/")
  if not resp or not resp.body then
    return nil
  end

  local version = resp.body:match("version:%s*([^\r\n]+)")
  local server  = resp.header and resp.header["server"]
  stdnse.debug1("gateway version: %s (server: %s)", version or "?", server or "?")

  -- 2) Does the version string match the advisory?
  local matches = (version and version:find(ADVISORY_VERSION, 1, true))
               or (server and server:find(ADVISORY_VERSION, 1, true))
  if not matches then
    return nil                      -- version does not match: nothing to report
  end

  -- Version matched: at minimum this is a suspicion
  vuln.state = vulns.STATE.LIKELY_VULN
  vuln.description = "Gateway reports version " .. ADVISORY_VERSION ..
                     ", which matches a published advisory."

  -- 3) Behavioural probe: a vulnerable gateway would leak a privileged
  --    response; a backported (patched) one stays merely "operational".
  local probe = http.get(host, port, "/vuln-check")
  local body = probe and probe.body or ""
  local vulnerable_behaviour =
       body:match("[Pp][Rr][Ii][Vv][Ii][Ll][Ee][Gg][Ee][Dd]")
    or body:match("accepted%-without%-auth")
    or body:match("[Dd][Ee][Bb][Uu][Gg]%-exposed")

  if vulnerable_behaviour then
    -- Behaviour confirms the flaw -> VULN
    vuln.state = vulns.STATE.VULN
    vuln.check_results = "Behavioral probe returned the privileged response"
  else
    -- Version matched but behaviour is clean -> stay LIKELY_VULN, clear it
    vuln.check_results =
      "Version matched but behavioral probe negative (backport suspected)"
  end

  -- 4) Share the verdict through the registry (for Task 8)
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
