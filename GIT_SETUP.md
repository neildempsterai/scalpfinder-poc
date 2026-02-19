# Git Setup – Cursor → GitHub → Lovable

Git is initialized and files are staged. Complete these steps to push to GitHub, then connect Lovable.

## 1. Set your Git identity (one-time)

```bash
git config --global user.email "your@email.com"
git config --global user.name "Your Name"
```

## 2. Create the initial commit

```bash
git commit -m "Initial commit: ScalpFinder POC v0.6.0-clean"
```

## 3. Create a GitHub repo

1. Go to [github.com/new](https://github.com/new)
2. Name it (e.g. `scalpfinder` or `scalpfinder-poc`)
3. Choose Public
4. Do **not** add README, .gitignore, or license (repo should be empty)
5. Click **Create repository**

## 4. Add remote and push

GitHub will show commands like these. Use your repo URL:

```bash
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO.git
git branch -M main
git push -u origin main
```

## 5. Connect Lovable to the repo

1. Open [Lovable](https://lovable.dev)
2. Create a new project or open an existing one
3. Go to **Settings → Integrations → GitHub**
4. Connect your GitHub account and install the Lovable app
5. Connect the project to your `scalpfinder` repo

Lovable will sync with the `main` branch. Edits in Lovable push to GitHub, and you can pull in Cursor to stay in sync.
