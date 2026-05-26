# Git 学习笔记

适用对象：当前这个 `agent-check` 项目，由你自己修改、自己使用、单独维护。

## 1. 先说判断

你现在这种情况，不需要先 fork 别人的仓库。

更适合你的做法是：

1. 先把当前目录当成你自己的本地 Git 仓库。
2. 学会提交、查看历史、回退到上一个版本。
3. 以后如果想放到 GitHub，再新建你自己的空仓库并推送上去。

只有在下面这种情况下，才更适合 fork：

- 你准备长期跟原作者的仓库保持更新
- 你想给原作者发 Pull Request

## 2. 当前项目现在的状态

下面这些动作已经做过了：

- 已执行 `git init`
- 已创建 `.git` 目录
- 当前分支名是 `main`
- 还没有任何提交
- 还没有连接任何 GitHub 远程仓库
- 已新增 `.gitignore`

`.gitignore` 已经排除了这些不适合提交的内容：

- `dist/`
- `build/`
- `__pycache__/`
- `.venv/`
- `cfg.local.json`
- 临时目录和运行中间文件

这一步很重要，因为 `cfg.local.json` 里可能有 API Key，不应提交到 GitHub。

## 3. `user.name` 和 `user.email` 要不要与 GitHub 一致

不要求完全一致，但建议这样理解：

### `user.name`

- 它是提交记录里的作者名
- 不一定非要和 GitHub 用户名一样
- 你想写 `6RESET9` 就可以

### `user.email`

- 它是提交记录里的作者邮箱
- 最好使用你 GitHub 账号里已经验证过的邮箱
- 如果邮箱没在 GitHub 里验证，仓库照样能用，但 GitHub 可能不会把提交记录归到你的账号下

如果你不想公开真实邮箱，可用 GitHub 的 noreply 邮箱。

常见做法有两个：

1. 用你已经绑定并验证过的邮箱，例如 `dihalishiji27@gmail.com`
2. 用 GitHub 提供的 noreply 邮箱

如果你目前只是自己用，先用 `dihalishiji27@gmail.com` 也完全可以。

## 4. GitHub 新建空仓库时怎么选

你现在这个项目已经在本地有文件了，所以 GitHub 上更适合建“真正的空仓库”。

创建时建议这样选：

- Repository name：你自己定，例如 `agent-check` 或 `pg-reviewer`
- Visibility：自己用的话建议先选 `Private`
- Add README：`Off`
- Add .gitignore：`No .gitignore`
- Add license：`None`

原因很简单：

- 本地已经有 `README.md`
- 本地已经有 `.gitignore`
- 如果 GitHub 先帮你建 README 或 license，远程仓库就不是空的了
- 你第一次 `git push` 时会多出一次历史合并，初学阶段不必给自己加这个步骤

## 5. 本项目的英文描述

你可以用短版：

`A desktop glossary review tool for Korean-to-Chinese translation QA, with batch review, retry, resume, and consistency checking.`

也可以用稍长一点的版本：

`PG Reviewer is a PySide6 desktop tool for Korean-to-Chinese glossary QA. It supports batch LLM-based review, automatic retry for failed entries, task resume after interruption, and consistency checking before writing results back to Excel.`

## 6. 你接下来要做的第一轮操作

### 第 1 步：设置提交作者

如果你想全局生效，执行：

```powershell
git config --global user.name "6RESET9"
git config --global user.email "dihalishiji27@gmail.com"
```

如果你只想给当前项目设置，执行：

```powershell
git config user.name "6RESET9"
git config user.email "dihalishiji27@gmail.com"
```

查看是否设置成功：

```powershell
git config --global --get user.name
git config --global --get user.email
```

或者查看当前仓库实际生效的值：

```powershell
git config --get user.name
git config --get user.email
```

### 第 2 步：看当前状态

```powershell
git status
```

你现在会看到很多 `untracked files`，意思是：

- 文件在你的文件夹里
- 但 Git 还没有开始跟踪它们

如果文件名显示成红色，不代表出错。这里只是 Git 用颜色提醒你：这些文件还没有加入版本记录。

如果中文文件名显示成类似下面这样：

```text
"Git\345\255\246\344\271\240..."
```

这通常不是文件坏了，而是 Git 把非 ASCII 路径转成了转义形式显示。

你可以执行：

```powershell
git config --global core.quotepath false
```

这样以后 Git 更可能直接显示中文文件名。

### 第 3 步：加入暂存区

因为 `.gitignore` 已经写好了，这一步可以先用：

```powershell
git add .
```

然后再看一次：

```powershell
git status
```

如果你看到 `Changes to be committed`，说明这些文件已经进入暂存区，准备参与下一次提交。

如果你发现有不该提交的文件先混进来了，可以用：

```powershell
git restore --staged 文件名
```

把它从暂存区拿出来。

### 第 4 步：做第一次提交

```powershell
git commit -m "chore: initial import"
```

这条命令会做两件事：

- 把暂存区内容写进 Git 历史
- 生成当前项目的第一个版本记录

如果提交成功，你会看到类似：

```text
[main (root-commit) 96389b1] chore: initial import
```

这里的意思是：

- `main`：当前分支名
- `root-commit`：这是这个仓库的第一条提交
- `96389b1`：这条提交的短 ID

如果你执行的是：

```powershell
git commit
```

而没有加 `-m`，Git 往往会打开编辑器让你手动输入提交说明。

对初学者来说，更省事的写法通常是：

```powershell
git commit -m "chore: initial import"
```

### 第 5 步：看历史

```powershell
git log --oneline
```

你会看到一条提交记录。以后每提交一次，这里都会多一条。

如果当前仓库还没设置远程地址，执行：

```powershell
git remote -v
```

可能什么都不输出。这表示：

- 本地仓库已经存在
- 但还没有和 GitHub 仓库建立连接

## 7. 把本地仓库传到 GitHub

先在 GitHub 新建空仓库，按第 4 节的选项来。

创建好以后，复制仓库地址，例如：

```text
https://github.com/你的用户名/agent-check.git
```

然后在本地执行：

```powershell
git remote add origin https://github.com/你的用户名/agent-check.git
git push -u origin main
```

解释一下：

- `git remote add origin ...`：给当前本地仓库绑定一个叫 `origin` 的远程地址
- `git push -u origin main`：把本地 `main` 分支推到 GitHub，并记住这个对应关系

做完后，以后只要执行：

```powershell
git push
```

通常就够了。

## 7.1 如果 GitHub 仓库已经不是空的

如果你在 GitHub 创建仓库时已经勾选了 `README` 或 `License`，那么远程仓库会先有一个提交。

这不会影响你本地执行 `git config`，因为：

- `git config user.name ...` 改的是本地仓库配置
- GitHub 上有没有 README、MIT License，和这条命令不是一回事

但它会影响你第一次 `git push`。

因为这时会变成：

- 本地有一条自己的首次提交
- 远程也有一条 GitHub 自动生成的首次提交
- 两边历史不是同一条线

这时通常有两种处理方法：

### 方法 A：最省事

如果 GitHub 仓库里还没有你在意的内容，删除它后重新创建一个空仓库：

- 不勾选 `README`
- 不勾选 `.gitignore`
- 不勾选 `License`

这样最适合初学阶段。

### 方法 B：保留现在这个远程仓库

先完成本地首次提交，再把远程内容拉下来合并：

```powershell
git remote add origin https://github.com/你的用户名/你的仓库名.git
git pull origin main --allow-unrelated-histories
git push -u origin main
```

如果拉取时打开了编辑器让你填写 merge 说明，保存退出即可。

## 8. 以后最常用的几个命令

### 看状态

```powershell
git status
```

### 看改了什么

```powershell
git diff
```

### 加入暂存区

```powershell
git add 文件名
git add .
```

### 把文件从暂存区拿出来

```powershell
git restore --staged 文件名
```

### 提交

```powershell
git commit -m "fix: adjust retry logic"
```

### 看提交历史

```powershell
git log --oneline --graph --decorate --all
```

### 推送到 GitHub

```powershell
git push
```

## 9. 适合你的日常使用习惯

建议你以后每次修改都按下面这个顺序做：

1. 改代码
2. `git status`
3. `git diff`
4. `git add ...`
5. `git commit -m "..."`
6. `git push`

这样做的好处是：

- 每次提交都比较清楚
- 出问题时更容易找到是从哪次修改开始的
- 你想回到旧版本时也更方便

## 10. 这一轮学习先记住三句话

1. `git status` 是你最常用的命令。
2. `git add` 是把修改放进暂存区，不是正式保存历史。
3. `git commit` 才是真正把一个版本写进历史。

## 11. 常见问题：`detected dubious ownership`

如果你看到类似下面的报错：

```text
fatal: detected dubious ownership in repository at 'E:/.../agent-check'
```

它的意思不是“你以前设置过 Git 全局用户名”，而是：

- 当前目录里已经有 `.git`
- 但这个 `.git` 目录是由另一个 Windows 用户创建的
- Git 为了安全，暂时不信任这个仓库

这类情况常见于：

- 仓库是别人创建的
- 仓库是管理员身份创建的
- 仓库是某个工具或沙箱账户创建的

### 先信任这个目录

```powershell
git config --global --add safe.directory "E:/怪谈上班/agent-check"
```

这一步的作用是告诉 Git：这个目录虽然拥有者不同，但你确认要继续用它。

### 如果信任后还是不能写 `.git/config`

如果后面又看到类似：

```text
could not lock config file .git/config: Permission denied
```

说明不只是 Git 的信任检查，还有文件权限问题。

如果这个仓库还没有任何提交，最简单的方法通常是：

1. 删除当前目录下的 `.git` 文件夹
2. 重新执行 `git init`
3. 再设置 `user.name` 和 `user.email`

因为这样会让新的 `.git` 由你当前的 Windows 用户自己创建。

## 12. 如果 `git commit` 进入编辑器

如果你执行的是：

```powershell
git commit
```

而不是：

```powershell
git commit -m "..."
```

Git 可能会打开默认编辑器，让你手动输入提交说明。

你之前看到的黑底界面，就是在编辑提交说明，不是报错。

### 在编辑器里完成提交

如果进入的是 Vim，最常见的做法是：

1. 按 `i`
2. 在最上面输入提交说明，例如：

```text
chore: initial import
```

3. 按 `Esc`
4. 输入 `:wq`
5. 回车

### 不想提交，直接退出

如果你只是误进去了，不想继续：

1. 按 `Esc`
2. 输入 `:q!`
3. 回车

### 对初学者更省事的方式

平时尽量直接用：

```powershell
git commit -m "fix: your message"
```

这样一般不会跳进编辑器。

如果你不喜欢这个编辑器，也可以改成记事本：

```powershell
git config --global core.editor notepad
```

## 13. 你现在已经完成到哪一步

你目前已经做成了这些事：

1. 本地仓库已初始化
2. 已完成第一次提交
3. 已连接 GitHub 远程仓库
4. 已把本地 `main` 推送到 `origin/main`
5. 已把远程的 `LICENSE` 合并回本地

所以对你现在这个项目来说，后面最常见的日常操作确实就是：

```powershell
git status
git diff
git add ...
git commit -m "..."
git push
```

## 14. README 怎么放到 GitHub

GitHub 仓库首页显示 README 的前提是：

- 仓库根目录有 `README.md`
- 这个文件已经被 Git 跟踪
- 已提交并推送到 GitHub

你现在的 `README.md` 还是未跟踪状态，所以：

- 本地有这个文件
- 但 GitHub 仓库首页还不会拿它来展示

等你改好 README 后，执行：

```powershell
git add README.md
git commit -m "docs: add project README"
git push
```

这样 GitHub 首页就会显示它。

如果你暂时不想公开 README，就先别 `add` 它。

## 15. GitHub Release 怎么做

Release 适合放这些内容：

- 稳定版本说明
- 可下载的 `exe`
- 更新日志

它和普通 `git push` 不是一回事：

- `git push` 是上传版本历史
- Release 是给别人看的“某个版本的正式发布页”

### 一个适合你的简单流程

1. 代码改完并测试
2. 提交并推送
3. 打包 `exe`
4. 选一个版本号，例如 `v0.1.0`
5. 创建 tag
6. 推送 tag
7. 在 GitHub 页面创建 Release，并上传打包文件

命令可以这样做：

```powershell
git tag v0.1.0
git push origin v0.1.0
```

然后去 GitHub：

1. 打开仓库页面
2. 点 `Releases`
3. 点 `Draft a new release`
4. 选择 `v0.1.0`
5. 写标题和说明
6. 上传打包出来的 zip 或 exe 目录压缩包
7. 发布

### 关于打包文件放哪

通常不建议把 `dist/` 直接提交进仓库。

更常见的做法是：

- 代码放 Git 仓库
- 打包产物放 GitHub Release 附件

这样仓库历史会更干净。

### 你这次可以直接照抄的版本

如果这是你当前项目的第二个大版本，可以这样做：

```powershell
git tag -a v2.0.0 -m "PG Reviewer 2.0"
git push origin v2.0.0
```

然后在 GitHub 的 Release 页面里：

- Tag 选 `v2.0.0`
- Release title 写 `2.0`
- 附件上传你打包好的 zip

如果你以后继续迭代，常见写法可以是：

- `v2.0.1`
- `v2.1.0`
- `v3.0.0`
