# Community pets

Made a pet? Keep it in **your own GitHub repository** and list it here. This repository only holds a small file that
points at your pet. The Pet Store (Settings → Pets → Pet Store) shows it with the other pets, with your name, and
downloads it straight from your repository.

Every listing is pinned to one commit of your repository, and the list keeps the SHA-256 of your pet's zip. AntiGem
refuses a download that differs, so what people get is exactly what was reviewed. Nothing you push later changes it
until a new version is reviewed and merged.

## List your pet

1. Make the pet as described in the [README](../README.md#make-your-own-pet): a folder with `store.json` and `pack/`
   (`pack.json` and the sheets). Its `id` is in `store.json`.
2. Copy `tools/` from this repository and run `python3 tools/build.py --pet path/to/your-pet`. It checks the pet like
   the pets here, makes `preview.png` (when you have none) and writes `<id>.zip` next to `store.json`.
3. Commit the folder with `store.json`, `preview.png` and `<id>.zip` to a public GitHub repository, push, and copy
   the full commit id (40 characters).
4. Fork this repository and add **one file**, `community/<id>.json`:

   ```json
   {
     "id": "my-pet",
     "owner": "your-github-name",
     "repo": "your-github-name/your-repo",
     "commit": "0123456789abcdef0123456789abcdef01234567",
     "path": "pets/my-pet"
   }
   ```

   | Field | What it is |
   | --- | --- |
   | `id` | Your pet's id: the same as in `store.json` and in the file name. Lowercase letters, digits and dashes. |
   | `owner` | Your GitHub user name. You open the pull request, and you own the listing from then on. |
   | `repo` | Your repository, `owner/name`. It must be under your account, or an organization you are a public member of. |
   | `commit` | The full commit to publish (not a branch or tag). |
   | `path` | The pet's folder in your repository (where `store.json` is), or `""` for the repository root. |

5. Open a pull request with only that file. A check downloads your pet at that commit, runs the same checks as the
   pets here and shows the preview. Then a maintainer looks at the pet and merges, or asks for changes.

## Publish an update

Raise `version` in `store.json`, run `python3 tools/build.py --pet` again, commit, push, and open a pull request that
changes `commit` in your `community/<id>.json`. People who got your pet see **Update** after the merge.

## Remove your pet

Open a pull request that deletes your `community/<id>.json`. Pets already downloaded keep working; it just leaves the
store.

## Rules

- **One owner per listing.** The GitHub user who adds `community/<id>.json` owns it: only they can change or remove
  it, and `owner` never changes.
- **Only your files.** A pull request that lists a pet may only add, change or remove `community/<id>.json` files its
  author owns. Send any other change in a separate pull request.
- **Unique ids.** An id is used once, by a pet here or a community one.
- **Every update is reviewed**, and needs a higher `version`.
- **Don't edit `index.json` or `dist/`.** They are written after the merge.
- The same art rules as every pet here: your own art (or art you may share under the licence you pick), no existing
  characters, brands or mascots, nothing unsafe for work. A pet that breaks them is removed.

The check is `tools/community.py`. You can run it yourself before opening the pull request:
`python3 tools/community.py --check` (Python 3.8+, nothing to install).
