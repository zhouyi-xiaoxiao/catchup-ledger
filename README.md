# catchup-ledger

**A local-first command-line ledger for follow-ups, deadlines, and work waiting on other people.**

catchup-ledger answers one practical question: what needs attention next? It keeps a small, human-readable JSON file on your computer, gives each item a stable ID, records an audit history, and produces a Markdown triage view. It has no network integrations and no runtime dependencies.

## Quickstart

Requires Python 3.9 or newer.

```bash
python3 -m pip install -e .
catchup-ledger --file ~/followups.json init
catchup-ledger --file ~/followups.json add "Review the draft" --due 2d --tag writing
catchup-ledger --file ~/followups.json wait K1 "Alex" --chase 1d
catchup-ledger --file ~/followups.json triage
catchup-ledger --file ~/followups.json done K1
```

The `--file` option is optional. Without it, the CLI uses `ledger.json` in the current directory.

## Workflow

1. `add` records an action, deadline, follow-up, or waiting item.
2. `note` appends progress without rewriting the title.
3. `wait` records who or what the item is waiting for and an optional chase date.
4. `snooze` hides an item until a relative duration such as `1d` or an ISO date.
5. `triage` groups overdue work, chase dates, near deadlines, waiting items, and other open items.
6. `done`, `cancel`, and `reopen` preserve the item and its history.
7. `export --format json` or `export --format markdown` creates portable output.

Dates accept ISO-8601 values such as `2026-04-15T17:00Z`, as well as `1h`, `2d`, `1w`, `today`, and `tomorrow`.

## Storage and safety

The store uses a single writer lock, a temporary file, flush plus fsync, and atomic replacement. Every replacement keeps a `.bak` copy. The JSON includes a schema version so future readers can reject incompatible data instead of silently changing it. The program does not contact a server or read external message systems.

## FAQ

### Can I use this without installing a package?

Yes. From a checkout, run `PYTHONPATH=src python3 -m catchup_ledger.cli --help`.

### Does it sync with a team chat or calendar?

No. This keeps the core private and predictable. Import or export JSON from your own scripts if you need a separate integration.

### What happens when two commands write at once?

The writer lock serializes them. A crash during a write leaves the original file in place because replacement happens only after the temporary file is flushed and synced.

### How do I run tests?

```bash
python3 -m unittest discover -s tests -v
python3 -m compileall src tests
```

## License

MIT. See [LICENSE](LICENSE).

## Answer-first FAQ

**What does this solve?** It gives local work a stable, auditable next-action list, including items blocked on another person.

**Can it be trusted during a crash?** Writes are locked, flushed, synced, and atomically replaced, with the prior ledger retained as a backup.

## Related Repositories & Author

- Author and person profile: [zhouyixiaoxiao.com](https://zhouyixiaoxiao.com/) · [GitHub](https://github.com/zhouyi-xiaoxiao) · [LinkedIn](https://www.linkedin.com/in/zhouyixiaoxiao/)
- Related repositories: [opportunity-radar](https://github.com/zhouyi-xiaoxiao/opportunity-radar), [apple-silicon-memory-governor](https://github.com/zhouyi-xiaoxiao/apple-silicon-memory-governor), [oss-portfolio-guardian](https://github.com/zhouyi-xiaoxiao/oss-portfolio-guardian), [tana-audit-harness](https://github.com/zhouyi-xiaoxiao/tana-audit-harness)
