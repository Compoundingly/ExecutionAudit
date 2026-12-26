# Contributing

Bug reports, feature ideas, venue adapters, documentation and independent checks of our results are all welcome, from anyone and in any level of English.

## Ways to help
- **Report a bug or suggest a feature:** open an issue with the matching form.
- **Reproduce a result:** run a report or an evidence script and tell us what you got, also when it agrees.
- **Add a venue adapter:** open an adapter issue first, so nobody builds the same one twice.
- **Improve the documentation:** a small pull request is enough.
- **Change calculations, matching or parsing:** open an issue first and describe the case with a synthetic example.

## Never attach real trading records
Not in issues, pull requests, tests or screenshots. Build a small synthetic example with invented numbers and identifiers, and say that it is synthetic. Report security problems privately, see [SECURITY.md](SECURITY.md).

## Pull requests
1. Fork, create a branch and keep the change to one topic.
2. Add a test. For calculations, show how the expected answer was worked out by hand.
3. Run `python3 tools/check_repo.py` and `python3 -m unittest discover -s tests`.
4. Fill in the pull request form: where the change comes from, new dependencies, and AI tools used, if any.

## How we review
Every outside contribution is treated as untrusted until it has been checked, whoever sends it. This is a rule for code, not a judgement about you.

| Kind of change | Review |
|---|---|
| Documentation, small interface changes, examples that do not run | maintainer review |
| Calculations, reconciliation, parsing, adapters, dependencies, network, security, workflows | maintainer review plus independent verification and security tests |

- Nothing is merged automatically, and contributors do not get write access.
- Checks on your pull request may wait until a maintainer has read the change.
- For a high-risk change we may write our own version from the problem description instead of merging the code. We then say so and credit the report or idea.
- We may decline a change that does not fit the [specification](docs/SPEC.md). We will explain why.

## License and credit
By submitting a contribution you agree that it is licensed under Apache-2.0, as section 5 of the [license](LICENSE) describes. Submit only work you are allowed to give, and name the source and license of anything you did not write. Authorship stays in the Git history.

Everyone follows the [code of conduct](CODE_OF_CONDUCT.md).
