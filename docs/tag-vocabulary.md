# Tag Vocabulary Guide

`config/tag-vocabulary.md` defines a typed, booru-style vocabulary that normalizes model-generated tags while preserving the original output in `tags_raw`.

## Nine tag types

- **Closed types** (unknown tags are kept and reported as proposals): `format`, `editing`, `audio`, `tone`, `intent`, `meta`
- **Open types** (specific tags allowed; spellings and parents enforced): `subject`, `technique`, `tool`

## Syntax

Under any `## <type> (open|closed)` heading, indented lines use:

```text
canonical_tag = alias_one, alias_two > parent_one, parent_two
```

- Multiple canonical tags can share a line separated by `;` or `,`.
- Text inside parentheses `(note)` is ignored by the parser.
- Searching for a parent tag (e.g. `game_feel`) automatically matches items tagged with any child tag (e.g. `hit_stop`).
- Hardware seen casually (`smartphone`, `phone`, `iphone`, `laptop`, `microphone`, `tablet`) is automatically moved from `tool` to `subject`.

## Applying changes

After editing `config/tag-vocabulary.md` (or setting `SAVED_LIBRARY_VOCAB` to your own file):

```bash
saved-library-tags vocab
```

Agents can also propose global alias/canonical/parent overrides via the undoable MCP tool `edit_vocabulary(...)` without editing the markdown file directly.
