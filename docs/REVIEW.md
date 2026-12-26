# Reviewing outside contributions

Principle: trust independently checked evidence, not people. Every external contribution is treated as possibly harmful, whoever sends it. That includes code, dependencies, build scripts, test files, settings, workflows, bot updates, and text written to steer an AI reviewer.

## Who decides
The maintainer, [@Compoundingly](https://github.com/Compoundingly), merges. Outside contributors never get write access. Nothing merges automatically. An approval by an AI tool is one opinion, not a security guarantee.

## Steps
1. **Read before running.** Read the whole diff on GitHub, including lock files, workflows, `tools/`, tests and fixtures. Do not approve the workflow run until this is done.
2. **Set the risk.** A pull request takes the highest level of any file it touches.

| Risk | Changes | Needed before merge |
|---|---|---|
| Low | documentation, small interface changes, examples that do not run | maintainer review |
| High | calculations, reconciliation, normalization, parsers, adapters, dependencies, network, security, workflows, `tools/`, repository settings | maintainer review, an independent check by someone or something that did not write the change, and the security tests that fit |

3. **Verify high-risk changes.** Recompute the expected answers separately. Test with malformed and hostile files. For a dependency: need, maintainer history, license, install scripts, transitive packages, exact version and hash.
4. **Use a clean-room version when that is safer.** Someone who has not seen the submitted code writes it from the problem description and the public specification. Credit the contributor for the report or idea. If any submitted code or test is kept, keep its authorship and license.
5. **Record it.** Write in the pull request what was checked, how, and by whom. Update `docs/PROVENANCE.md`.

## Where outside code may run
Only in a disposable environment made for that one review and deleted afterwards: a GitHub-hosted runner with a read-only token and no secrets, or a throwaway virtual machine.
- No accounts, tokens, keys, wallets, private repositories, trading records or personal files inside, and no folder shared with the host.
- Install only pinned dependencies, with install scripts off. In a virtual machine, then switch the network off before the outside code runs. The hosted checks keep it on, so nothing worth stealing may ever be in them.
- Results come out as text only. Nothing built there is released.

Never on a maintainer's own computer or on any production system. An ordinary session with an AI coding tool does not qualify either if it runs on such a computer or has accounts or private repositories connected. Such a session may read the diff as untrusted text, but not run it.

## Workflows
- Trigger outside code with `pull_request` only. Never `pull_request_target` or `workflow_run`.
- Read-only permissions, no secrets, no self-hosted runners, actions pinned to a full commit.
- Release jobs, once they exist, run only from protected `main`, after the maintainer's approval, and never share a job or cache with pull request code.
