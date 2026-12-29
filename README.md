# Aeri Playlist Check · v1.0.0

只读检查 Aeri 歌单中引用的音频路径。曲库目录还在且非空时，逐个列出缺失文件。目录为空或不存在时，按歌单和目录汇总受影响条目。空目录也可能只是没有文件，报告不能证明磁盘已拔出。

Standalone offline companion for [Aeri #278](https://github.com/aeriplayer/aeri/issues/278). Reads a trusted SQLite snapshot and checks the filesystem on demand. It does not modify Aeri, integrate with PlayerState, replace aeri health, remap paths or repair playlists.

## 试用 / Try it

Python 3.10+ with SQLite. No external dependencies. From the extracted folder:

~~~sh
python example.py
python -m unittest -v
python playlist_check.py --help
~~~

示例只创建临时模拟库和空白测试文件，预期显示四行。Mix 和 Road 各有一条 lost.mp3，Mix 还有一条库外缺失文件和一个涉及两条记录的 USB 目录。队列独有曲目不列入报告。

Expect four findings. Mix and Road each reference lost.mp3. Mix also has one outside file and two entries under an unavailable USB folder. No real music is required.

## 检查实际库 / Use a real snapshot

在保存音乐的原系统上运行。使用自己信任的、已关闭且完整的 Aeri 数据库或一致的 SQLite 备份。不要在播放器写入时直接复制主库。不要为绕过检查而删除 WAL 等附属文件。输出包含本地路径和歌单名，请勿公开。

~~~sh
python3 playlist_check.py "/path/to/backup/library.db" --timeout 30
~~~

Use a complete, closed, trusted Aeri database on its original filesystem. Never point this at a changing database. SQLite immutable read mode assumes a stable snapshot. Sidecars cause refusal. Do not delete them. Stored paths are probed as-is, which can wake disks or contact mounted network shares. Reports contain local paths and playlist names.

- **0** — All checked playlist files present / 歌单文件均在。
- **1** — Findings / 有缺失文件或不可用目录。
- **2** — Incomplete, unreadable, invalid or timed out / 检查不完整、权限不足、输入错误或超时。

The innermost configured root wins. Outside all roots the immediate parent is used. Any directory entry makes a folder nonempty. File presence overrides the stored missing flag. Each unique path is probed once per run, including direct queue tracks. Only playlist entries count toward findings. Counts include repeated entries. Run again after reconnecting a drive or moving files. A timeout discards incomplete results. No audio decoding or file identity matching.

## 验证与限制 / Verification and limits

v1.0.0 首版。10 组测试分别用最小模拟表和上游 10 份迁移脚本创建的测试库运行。只在 Windows 上用合成路径验证，未在 macOS 或 Linux 中启动 Aeri，也未使用私人曲库。不要用 Windows 检查复制来的 Unix 绝对路径。

Tested on Windows with synthetic paths and records using both a minimal schema and [the ten upstream migrations](https://github.com/aeriplayer/aeri/tree/17151ab67c49e0061502c6130f9a0e97b1efde98/crates/aeri-library/src/migrations). No live macOS/Linux player test. Requires the direct queue track column added by migration 0010. See [Aeri's folder rule](https://github.com/aeriplayer/aeri/issues/255). For integration tests with a trusted checkout of that exact revision, set AERI_MIGRATIONS to the absolute path of its crates/aeri-library/src/migrations folder and rerun the tests with SQLite 3.37+. The tests execute those SQL files only in temporary databases.

MIT. Independent Python implementation. No upstream source, migrations, databases or audio included.
