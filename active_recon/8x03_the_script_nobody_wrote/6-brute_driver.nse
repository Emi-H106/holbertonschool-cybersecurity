local brute = require "brute"
local creds = require "creds"
local nmap = require "nmap"
local shortport = require "shortport"
local stdnse = require "stdnse"

description = [[
Credential auditing for the Talvi management service, implementing the
brute library Driver contract. The Driver connects, sends AUTH <user>
<pass> for each candidate supplied by unpwdb through the brute engine, and
returns a creds.Account on AUTH-OK or a brute.Error otherwise. Valid
accounts are recorded through creds and written to the Nmap registry.
]]

---
-- @usage
-- nmap -sT -Pn -p 9700 --script ./6-brute_driver.nse --script-args userdb=wordlists/task6-users.txt,passdb=wordlists/task6-passwords.txt talvi.example
--
-- @output
-- PORT     STATE SERVICE
-- 9700/tcp open  talvi-mgmt
-- | 6-brute_driver:
-- |   Accounts:
-- |_    svc-monitor:Spring2023! - Valid credentials

author = "Your Name"
license = "Same as Nmap--See https://nmap.org/book/man-legal.html"
categories = {"auth", "intrusive"}

portrule = shortport.port_or_service(9700, "talvi-mgmt", "tcp", "open")

-- ===== Driver class =====
Driver = {}
Driver.__index = Driver

function Driver:new(host, port)
  local o = setmetatable({}, Driver)
  o.host = host
  o.port = port
  return o
end

function Driver:connect()
  self.socket = nmap.new_socket()
  self.socket:set_timeout(5000)
  local status, err = self.socket:connect(self.host, self.port)
  if not status then
    return false, brute.Error:new("connect failed: " .. tostring(err))
  end
  -- Read and discard the greeting banner
  self.socket:receive_lines(1)
  return true
end

function Driver:login(username, password)
  local status = self.socket:send("AUTH " .. username .. " " .. password .. "\r\n")
  if not status then
    local err = brute.Error:new("send failed")
    err:setRetry(true)
    return false, err
  end

  local ok, data = self.socket:receive_lines(1)
  if not ok then
    local err = brute.Error:new("no response")
    err:setRetry(true)
    return false, err
  end
  stdnse.debug1("AUTH %s/%s -> %s", username, password, data)

  if data:match("AUTH%-OK") then
    -- Record the hit in the Nmap registry for Task 8 consolidation
    nmap.registry.talvi = nmap.registry.talvi or {}
    nmap.registry.talvi[self.host.ip] = nmap.registry.talvi[self.host.ip] or {}
    nmap.registry.talvi[self.host.ip].creds = nmap.registry.talvi[self.host.ip].creds or {}
    table.insert(nmap.registry.talvi[self.host.ip].creds, username .. ":" .. password)
    return true, creds.Account:new(username, password, creds.State.VALID)
  end

  -- AUTH-FAIL (or anything else): wrong credentials
  return false, brute.Error:new("invalid credentials")
end

function Driver:disconnect()
  if self.socket then
    self.socket:close()
  end
  return true
end

-- ===== Action: hand the Driver to the brute engine =====
action = function(host, port)
  local engine = brute.Engine:new(Driver, host, port)
  engine.options.script_name = SCRIPT_NAME
  local status, result = engine:start()
  return result
end
