# Contributing

## Development

```sh
git clone https://github.com/stevethetechguy/asink-cli.git
cd asink-cli
uv sync
uv run pytest
```

All the code is in `src/asink/cli.py`. It uses only the Python standard library; please keep it that way.

Work on a branch, and open a pull request against `main`. The tests run on every pull request.

## Releasing

1. In the pull request, set the new `version` in `pyproject.toml`, add a section for it at the top of `CHANGELOG.md`, and update the version in the README. The tests fail if these disagree.
2. Merge the pull request.
3. Tag `main` and push the tag:

   ```sh
   git checkout main && git pull
   git tag v1.2.3
   git push origin v1.2.3
   ```

The release workflow checks that the tag matches the version and is on `main`, runs the tests, builds the package, publishes it to PyPI, and publishes the GitHub Release with that version's changelog section.

Versions follow [Semantic Versioning](https://semver.org).
