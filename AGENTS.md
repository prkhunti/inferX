# InferX development

- Keep inference and benchmark routes on the same server-owned model catalog.
- Use synthetic prompts and the offline echo backend for tests. Keep hosted keys out of Git.
- Run `make lint`, `make typecheck` and `make test` against the running development stack.
- After changes to serving or database behavior, run `make migrate` and `make smoke`.
- Rebuild the dashboard after changes to its proxy or dependencies.
