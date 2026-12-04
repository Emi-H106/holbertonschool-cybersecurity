The Cartographer

### DNS module — Library choice

The DNS module uses dnspython to perform DNS queries and parse structured DNS records without invoking external commands. This provides direct access to record fields, configurable timeouts, and explicit exception handling. All queries are checked against the authorized scope and sent to the designated lab resolver. Missing records and DNS failures are handled without discarding previously collected findings. External references are retained as evidence but are not actively investigated.