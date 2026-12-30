# Decisions

Why things are the way they are. Each entry says what was decided, why, and what would change it.

## 1. Shadowrocket rules map onto INCY's buckets with little loss

**Decision.** INCY's profile has three buckets (direct, proxy, block) and `GlobalProxy` for everything else.
Shadowrocket's ordered rules become:

| Shadowrocket | INCY |
|---|---|
| `DOMAIN-SUFFIX` | `domain:` |
| `DOMAIN` | `full:` |
| `DOMAIN-KEYWORD` | `keyword:` |
| `DOMAIN-WILDCARD` | `regexp:` |
| `IP-CIDR` | the CIDR |
| `GEOIP` | `geoip:` |
| `FINAL` | `GlobalProxy` |

- **Always prefixed.** A bare string in an Xray domain list is a substring match, not a domain, so every entry
  carries its kind.
- **Cyrillic becomes punycode.** Xray matches the punycode name: `*.рф` is `domain:xn--p1ai`.

**Why.** It is what INCY consumes. It was verified against real Xray: the routing cases and `tools/xray_check.py`.

**What would change it.** INCY gaining port or process rules in profiles. Then the dropped `DST-PORT` voice
rules could come back.

## 2. `skip-proxy` is not a routing rule

**Decision.** `skip-proxy` names (`*.ru`, `*.su`, `*.рф` in `sr_ru_geo`) are reported, not routed.
`--skip-proxy-direct` gives the other reading.

**Why.** On iOS, `skip-proxy` moves those connections from the app's HTTP-proxy layer to its TUN, where the rules
still decide (Surge manual, "Misc Options"; misha's own comment in the config says the same). In Shadowrocket a
`.ru` site goes direct because its IP is Russian, and a blocked `.ru` site hosted abroad goes through the tunnel.
`sr_nonru_basic` only makes sense under this reading: it lists `*.ru` in skip-proxy *and* sends `.ru` to the
proxy.

**What would change it.** Shadowrocket documentation saying otherwise.

## 3. RU direct matches Russia by name, not only by IP

**Decision.** RU direct adds `geosite:category-ru`, misha's bank list (the ~100 entries outside the Russian zones
survive pruning), and his community list forced to the proxy.

**Why.** A name INCY does not list as direct is resolved by its remote DNS, through the tunnel. A Russian service
with foreign edges (Yandex, VK) can then come back with a foreign IP and get tunnelled, which is exactly what a
bank app objects to. Matching by name first makes the DNS answer irrelevant.

**The price.** A blocked `.ru` site hosted abroad also matches by name and goes direct, unless it is on the proxy
list and the client honours `RouteOrder` (§4). The literal port keeps Shadowrocket's behaviour for anyone who
prefers it.

**What would change it.** Bank apps that stop caring about the IP, or a curated "blocked .ru" list small enough to
force to the proxy.

## 4. `RouteOrder: block-proxy-direct`, set from the config's first policy

**Decision.** `RouteOrder` comes from the first non-block policy in the config's `[Rule]` order.

**Why.** Shadowrocket is first-match; INCY is buckets. They disagree only where a proxy entry sits inside a direct
one: three sites in RU direct (seasonvar.ru, grani.ru, novayagazeta.ru). Happ documents `RouteOrder`, and
RoscomVPN and PinRouting ship it in their INCY profiles. INCY's own documentation does not mention it.

**What would change it.** INCY documenting a different field, or a phone test showing it is ignored. Then those
three go direct, as they would in Shadowrocket if their IPs were Russian.

## 5. `DomainStrategy` follows `no-resolve`

**Decision.** `IPIfNonMatch` if any IP rule in the config resolves names (no `no-resolve`), else `AsIs`.

**Why.** That is Shadowrocket's semantics. Inclusion profiles resolving every unlisted name would add a DNS round
trip to most connections for nothing.

## 6. "Everything else" is the default outbound, never a catch-all rule

**Decision.** `tools/xray_check.py` compiles `GlobalProxy` as Xray's default outbound (the first one).

**Why.** `IPIfNonMatch` re-matches by IP only when *no* rule matched. A trailing `network: tcp,udp` rule matches
in the first pass, so `geoip:ru` never fires for names. The first version of the harness did exactly that, copied
from 3x-ui's JSON-subscription code, and sent a Russian-hosted test site into the tunnel.

**What would change it.** Nothing; it is how Xray works. It matters for anyone writing full Xray configs.

### Keep the routing cases independent of the runner's DNS

With system DNS, the same name can resolve to a Russian IP on one runner
and a foreign IP on another. That changes whether Xray reaches the default
outbound under `IPIfNonMatch`.

Give every test name a static answer. Keep explicit answers and use the
foreign control IP for other names regardless of the expected outbound.
Use a Russian answer for `habr.com` so losing its explicit proxy rule cannot
pass by falling through to the proxy default. Use numeric loopback instead
of Xray's system resolver. Recheck the control addresses when geodata changes.

These cases test the compiled routing rules. A device can use different
DNS answers, geodata or rule ordering.

## 7. Publish all or nothing, and keep `LastUpdated` stable

**Decision.** `--strict`, a sanity gate per profile, atomic renames, and only changed files. `LastUpdated` moves
only when the rules change.

**Why.** A partial build can misroute traffic until the next successful refresh.
[INCY checks for a newer timestamp](https://github.com/INCY-DEV/incy-docs/blob/main/ru/dev-docs/routing.en.md).
When rules change, use the later of current Unix time and one second after
the previous valid value. This covers two builds in one second and clock
rollback. An unchanged profile keeps its timestamp. Scheduled geodata
checks run independently.

After a clock rollback the value can lead wall time. If the timestamp
cannot advance within the supported range, refuse the build before writing
files. Revisit this policy if a client rejects future values. Restoring a
volume older than the device's copy can lose the last timestamp.

## 8. Standard library only, Loyalsoldier for validation only

**Decision.** The Python package uses the standard library. The stdlib IDNA 2003 codec is enough for the Cyrillic names in the lists
(checked against IDNA 2008 on every entry). The geo files only validate and prune; phones use whatever INCY
downloads from the profile's `Geositeurl`.

**What would change it.** A list with names where IDNA 2003 and 2008 disagree (ß, ς, joiners). Then add `idna`.

## 9. Liveness and freshness are separate

**Decision.** `/healthz` says only that the process is up. Staleness is in `/status`.

**Why.** An upstream outage is not something a restart fixes, and the last good profiles keep being served
meanwhile. A health check that failed on staleness would roll back good deploys during an outage.


## 10. Validate and publish complete generations

**Decision.** The routing suite reads the validator checksum from the production Dockerfile.
It also runs the same profiles through the older INCY client core so a validator upgrade
cannot silently drop support for that client. Retire that check when support ends.
Each generated profile must pass `xray run -test` with the geodata used to build it. The compiler uses
blackhole outbounds, so validating rules opens no connections. A downloaded geo file is checked before the
build uses it. Cache replacement also waits for all profiles to pass.

**Why.** Rule counts, required entries and protobuf tag names cannot detect every configuration Xray
rejects. The last good profiles remain available during a failed build. A single symlink rename makes the
entire tested generation visible, and the read lock keeps /status and HTTP metadata coherent. An upgraded
service serves the existing profiles while the first validated generation builds. The original public
directory remains available if the deployment rolls back to an older image.

## 11. Recover from damaged local state

The scheduler treats an unreadable success time or an incomplete set of profiles as a reason to rebuild
on startup. A temporary filesystem error during a build uses the same retry schedule as an upstream outage.
A failed attempt to record the error must not terminate the scheduler.

A profile must pass the basic build checks before being served. The metadata cache holds at most two
sets of profiles and keys entries by slug and exact bytes. This keeps repeated reads cheap and catches
in-place edits even if the file size and modification time stay unchanged. Xray validation runs at build time.

## 12. Check what each required rule does

Xray accepts a valid tag in the wrong list. For example, moving `geoip:ru` to
`ProxyIp` reverses the intended route for Russian IPs. Keeping it in both lists
also sends them through the proxy when proxy rules come first.

Check the exact list for each required tag, the bucket order and the domain
strategy at build time and on read. More specific exceptions remain valid.
A failed candidate leaves the current generation in place. If an upstream
change deliberately alters these policies, review the destination cases before
changing the expectations. The standalone converter still follows its input.

## 13. Keep remote dependencies inside the configured sources

Remote configs may include relative paths. Resolve them against their URL,
including paths starting with a slash. Allow HTTPS on the source origin,
GitHub, raw GitHub and the supported jsDelivr endpoints. Check redirects
before following them, allowing GitHub release assets as a redirect target.
The offline mirror must resolve inside its root. Explicit local config
files still support relative local lists.

The fourth nested include fails a strict build instead of silently omitting
rules. An unexpected provider or redirect can stop updates. Review the
new origin and test a live build before changing this boundary. A trusted
download location does not establish that its contents are correct.

## Credits

- **Configs and lists:** [misha-tgshv/shadowrocket-configuration-file](https://github.com/misha-tgshv/shadowrocket-configuration-file)
  and the «Про Shadowrocket на русском» community.
- **More lists:** [blackmatrix7/ios_rule_script](https://github.com/blackmatrix7/ios_rule_script) and
  [toneywhitez/zkeen_rules](https://github.com/toneywhitez/zkeen_rules).
- **Geo data:** [Loyalsoldier/v2ray-rules-dat](https://github.com/Loyalsoldier/v2ray-rules-dat).
- **Routing core:** [Xray-core](https://github.com/XTLS/Xray-core).
- **Profile format:** [INCY's documentation](https://github.com/INCY-DEV/incy-docs).

Upstream authors retain rights to their lists.
