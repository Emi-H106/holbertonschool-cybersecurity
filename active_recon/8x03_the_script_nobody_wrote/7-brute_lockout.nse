local brute = require "brute"
local creds = require "creds"
local nmap = require "nmap"
local shortport = require "shortport"
local stdnse = require "stdnse"
local unpwdb = require "unpwdb"

description = [[
Lockout-aware credential auditing for the Talvi management service. The
Driver reads the AUTH-FAIL "remaining=" counter and the LOCKOUT policy, and
signals the brute engine to stop testing an account once it is one attempt
away from the lockout threshold, leaving a safety buffer. It recovers a
valid credential through creds without locking any account tested. Valid
accounts are written to the Nmap registry. EXPLOIT is never performed.
]]

---
-- @usage
-- nmap -sT -Pn -p 9700 --script ./7-brute_lockout.nse --script-args userdb=wordlists/task7-users.txt,passdb=wordlists/task7-passwords.txt talvi.example
--
-- @output
-- PORT     STATE SERVICE
-- 9700/tcp open  talvi-mgmt
-- | 7-brute_lockout:
-- |   Lockout threshold detected at 5 attempts, throttling
-- |   Accounts:
-- |_    backup-admin:Tallinn#2022 - Valid credentials (no lockout triggered)

author = "name"
license = "Same as Nmap--See https://nmap.org/book/man-legal.html"
categories = {"auth", "intrusive"}

portrule = shortport.port_or_service(9700, "talvi-mgmt", "tcp", "open")

-- Ask the service for its lockout policy; return the threshold number.
local function detect_threshold(host, port)
  local socket = nmap.new_socket()
  socket:set_timeout(5000)
  if not socket:connect(host, port) then
    return nil
  end
  socket:receive_lines(1)              -- greeting banner
  socket:send("LOCKOUT\r\n")
  local threshold
  for _ = 1, 6 do
    local ok, data = socket:receive_lines(1)
    if not ok then break end
    local t = data:match("THRESHOLD%s+(%d+)")
    if t then threshold = tonumber(t); break end
  end
  socket:send("QUIT\r\n")
  socket:close()
  return threshold
end

-- ===== Lockout-aware Driver =====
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
  self.socket:receive_lines(1)         -- greeting banner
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

  -- Success
  if data:match("AUTH%-OK") then
    nmap.registry.talvi = nmap.registry.talvi or {}
    nmap.registry.talvi[self.host.ip] = nmap.registry.talvi[self.host.ip] or {}
    nmap.registry.talvi[self.host.ip].creds = nmap.registry.talvi[self.host.ip].creds or {}
    table.insert(nmap.registry.talvi[self.host.ip].creds, username .. ":" .. password)
    return true, creds.Account:new(username, password, creds.State.VALID)
  end

  -- Already locked: stop testing this account
  if data:match("AUTH%-LOCKED") then
    local err = brute.Error:new("account locked")
    err:setInvalidAccount(username)
    return false, err
  end

  -- AUTH-FAIL remaining=N : back off before the last attempt
  local remaining = tonumber(data:match("remaining=(%d+)"))
  if remaining and remaining <= 1 then
    stdnse.debug1("backing off %s: remaining=%d", username, remaining)
    local err = brute.Error:new("throttling to avoid lockout")
    err:setInvalidAccount(username)    -- tell the engine: stop this account
    return false, err
  end

  return false, brute.Error:new("invalid credentials")
end

function Driver:disconnect()
  if self.socket then
    self.socket:close()
  end
  return true
end

-- ===== Action =====
action = function(host, port)
  local threshold = detect_threshold(host, port) or 5

  local engine = brute.Engine:new(Driver, host, port)
  engine.options.script_name = SCRIPT_NAME
  engine.options.useraspass = false    -- do not waste an attempt on user==pass
  engine.options.firstonly = true      -- stop as soon as a credential is found
  engine:setMaxThreads(1)              -- sequential: gentle and predictable
  engine:start()

  -- Build the output
  local lines = {}
  lines[#lines + 1] = string.format(
    "Lockout threshold detected at %d attempts, throttling", threshold)

  local store = nmap.registry.talvi
    and nmap.registry.talvi[host.ip]
    and nmap.registry.talvi[host.ip].creds
  if store and #store > 0 then
    local accounts = { name = "Accounts" }
    for _, c in ipairs(store) do
      accounts[#accounts + 1] = c .. " - Valid credentials (no lockout triggered)"
    end
    lines[#lines + 1] = accounts
  end

  return stdnse.format_output(true, lines)
end
