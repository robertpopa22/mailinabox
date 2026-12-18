# Selective IMAP sent-folder audit

Edition 0.22.0 installs this feature in the mail zone on Dovecot 2.3.21 and 2.4.5. The filter derives the exempt destinations from the server's effective IMAP special-use roles. It never changes those roles, subscriptions or messages. With no recognized sent mailbox it stops for review.

## Operation

The diagnostic listens for completed SELECT, EXAMINE, STATUS, SUBSCRIBE, CREATE, APPEND, COPY, MOVE, UID COPY and UID MOVE commands referring to known alternative sent folders. Both rejected and successful requests matter. A STATUS or SELECT may be a harmless discovery operation. An APPEND or COPY merits checking the client settings. Check the effective roles again after intentional changes.

The Dovecot exporter sends timestamps, account, endpoint if available, command name and result to a per-candidate path on 127.0.0.1 port 19782. Arguments and response bodies stay out of the export. The loopback collector uses the Python standard library, a systemd dynamic user and a private log directory. The listener serves no journal data. It accepts locally submitted events and does not authenticate the submitting process. Treat this as a diagnostic feed. It cannot prove who used a shared account or identify a machine behind NAT without independent records.

The match is intentionally limited. Dovecot 2.4 uses single-character boundaries for quoted names in wildcard expressions. Unusual folder names can match, and literal encodings, localized spellings outside the configured list, or events lost during service interruption can be missed. The collector does not retry failed delivery. An empty log alone cannot prove that a workstation is correctly configured.

## Deployment and verification

Run the edition's mail setup or, from the checkout, run only the installer below as root. The latter does not run other setup zones. Original managed files and an absence manifest are retained under `/var/backups/miab-sent-audit/`. A 2.4 standalone profile receives a dedicated include. The edition's profile reconciler preserves that include.

```sh
python3 -IB setup/geseidl_edition/zones/mail/install_sent_audit.py
systemctl is-enabled miab-sent-audit
systemctl is-active miab-sent-audit dovecot
doveconf -n | grep '^metric miab_old_'
doveadm stats dump | awk '$1 ~ /^miab_old_/ && $2 == "duration" {print $1, $3}'
journalctl -u miab-sent-audit --since today --no-pager
```

A changed configuration reloads Dovecot. Existing clients can disconnect and reconnect. An unchanged healthy run skips reload. Check active sessions and mail service after changes. With an authorized test account, issue read-only STATUS requests for the normal folder and a known alternative. Verify only the alternative appears, with the expected response. On a network connection check the peer address and port. Keep probes distinct from user activity.

## Retention and failure handling

The service uses UTC calendar days. Daily JSON lines reside in `/var/log/miab-sent/YYYY-MM-DD.jsonl`. At startup and day changes it compresses older days, verifies the archive before replacing each source and expires days aged 30 or more. The day in progress counts toward the 30 days. Downtime defers housekeeping until startup. The directory is mode 0700, new files 0600. The limits are 8 MiB per UTC day and 256 MiB overall. Further writes at the threshold are dropped with a service warning. Check journal warnings, available capacity, the listener and Dovecot statistics when diagnosing gaps. Rotation is internal, so avoid a second logrotate rule on these files.

For rollback, first disable the installer hook in the edition version being used. Restore only the managed Dovecot fragment and include from the corresponding backup, accounting for any later edits. Validate with `doveconf -n` before reload. After verification stop and disable the collector, restore its previous files or remove only files recorded as newly created, and reload the systemd manager. Preserve the journal under the same access and retention policy. If the collector remains stopped, handle expiry separately.

Test using `python3 -m pytest -q tests/test_sent_audit.py tests/test_dovecot24.py`. Also exercise a disposable Dovecot configuration on each supported release before rollout. See [Dovecot events](https://doc.dovecot.org/2.3/admin_manual/list_of_events/) and the [2.4 exporter configuration](https://doc.dovecot.org/2.4.2/core/config/events/export).
