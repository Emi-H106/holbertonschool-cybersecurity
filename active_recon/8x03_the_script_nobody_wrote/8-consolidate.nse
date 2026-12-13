local nmap = require "nmap"
local stdnse = require "stdnse"

description = [[
Consolidates findings written to the Nmap registry by the Talvi scripts
(version detection, behavioral vulnerability confirmation, and credential
auditing) into a single assessment line per host. This finding -- a
confirmed unauthenticated command interface combined with a recovered
valid credential on the fingerprinted service -- only appears when the
suite runs together as one workflow; no individual script states it.
]]

---
-- @usage
-- nmap --script "./3-talvi_version.nse,./4-talvi_vuln.nse,./6-brute_driver.nse,./8-consolidate.nse" -p 9700 talvi.example
--
-- @output
-- Post-scan script results:
-- | 8-consolidate:
-- |_  Talvi-MGMT 2.1.7 on 9700: confirmed command interface + valid svc-monitor creds = full management access path

author = "Your Name"
license = "Same as Nmap--See https://nmap.org/book/man-legal.html"
categories = {"discovery", "safe"}

-- Run once, after every other script, regardless of which ports were scanned.
postrule = function()
  return nmap.registry.talvi ~= nil
end

action = function()
  local out = {}

  for ip, data in pairs(nmap.registry.talvi) do
    local version_info = data.version
    local vuln_info     = data.vuln
    local creds_list    = data.creds

    -- Only surface the combined finding when all three pieces are present.
    if version_info and vuln_info and vuln_info.state == "VULN"
       and creds_list and #creds_list > 0 then

      local username = creds_list[1]:match("^([^:]+):")

      local line = string.format(
        "Talvi-MGMT %s on %d: confirmed command interface + valid %s creds = full management access path",
        version_info.version, version_info.port, username)

      table.insert(out, line)
    end
  end

  if #out == 0 then
    return nil
  end

  return stdnse.format_output(true, out)
end
