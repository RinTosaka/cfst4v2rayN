from __future__ import annotations

import csv
import ipaddress
import json
import shutil
import sqlite3
import subprocess
import sys
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from shutil import which


REPO_ROOT = Path(__file__).resolve().parent
CFST_REPO = "XIU2/CloudflareSpeedTest"
CFST_RELEASES = f"https://github.com/{CFST_REPO}/releases"
CFST_LATEST_API = f"https://api.github.com/repos/{CFST_REPO}/releases/latest"


def _now_stamp() -> str:
    return datetime.now().strftime("%Y_%m_%d_%H_%M_%S")


def _prompt(text: str, default: str | None = None) -> str:
    suffix = f"（默认：{default}）" if default else ""
    raw = input(f"{text}{suffix}：").strip()
    return raw if raw else (default or "")


def _prompt_choice(text: str, choices: dict[str, str], default_key: str) -> str:
    while True:
        print(text)
        for key, desc in choices.items():
            print(f"  {key}. {desc}")
        ans = _prompt("请输入选项", default_key).strip()
        if ans in choices:
            return ans
        print("输入无效，请重新输入。\n")


def _resolve_path(p: str) -> Path:
    return Path(p).expanduser().resolve()


def _prompt_existing_file(label: str, default_path: str) -> Path:
    while True:
        p = _resolve_path(_prompt(label, default_path))
        if p.exists() and p.is_file():
            return p
        print(f"文件不存在：{p}")


def _prompt_existing_dir_or_exe(label: str, default_path: str) -> Path:
    while True:
        p = _resolve_path(_prompt(label, default_path))
        download_dir = p if p.suffix.lower() != ".exe" else p.parent

        if p.exists() and p.is_dir():
            exe = p / "cfst.exe"
            if exe.exists() and exe.is_file():
                return exe
            print(f"未找到 cfst.exe：{exe}")
        elif p.exists() and p.is_file() and p.name.lower() == "cfst.exe":
            return p
        else:
            print(f"路径无效：{p}")

        _ = _prompt_choice(
            "请选择下一步：",
            choices={
                "1": "重新输入 cfst 路径",
                "2": "使用 curl 自动下载并解压",
            },
            default_key="1",
        )
        if _ == "2":
            exe = _download_and_extract_cfst(download_dir)
            if exe is not None:
                return exe


def _safe_extract_zip(zip_path: Path, dst_dir: Path) -> None:
    dst_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        for member in zf.infolist():
            member_path = (dst_dir / member.filename).resolve()
            if not str(member_path).startswith(str(dst_dir.resolve())):
                raise RuntimeError(f"检测到不安全的压缩包路径：{member.filename}")
        zf.extractall(dst_dir)


def _download_and_extract_cfst(download_dir: Path) -> Path | None:
    if which("curl") is None:
        print("未找到系统 curl 命令，无法自动下载。请手动从 Releases 下载并解压：")
        print(f"  {CFST_RELEASES}\n")
        return None

    download_dir.mkdir(parents=True, exist_ok=True)
    print(f"准备下载 cfst 到目录：{download_dir}")

    try:
        tag_proc = subprocess.run(
            ["curl", "-sL", CFST_LATEST_API],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except Exception as e:
        print(f"调用 curl 失败：{e}")
        print(f"请手动从 Releases 下载：{CFST_RELEASES}\n")
        return None

    stdout_text = tag_proc.stdout or ""
    if tag_proc.returncode != 0 or not stdout_text.strip():
        print("获取最新版本信息失败（可能需要联网或代理）。")
        print(f"你也可以手动从 Releases 下载：{CFST_RELEASES}\n")
        return None

    try:
        tag = json.loads(stdout_text).get("tag_name")
    except Exception:
        tag = None

    if not tag:
        print("解析最新版本 tag 失败。")
        print(f"你也可以手动从 Releases 下载：{CFST_RELEASES}\n")
        return None

    url = f"https://github.com/{CFST_REPO}/releases/download/{tag}/cfst_windows_amd64.zip"
    zip_path = download_dir / f"cfst_windows_amd64_{tag}.zip"

    print(f"最新版本：{tag}")
    print(f"开始下载：{url}")
    dl = subprocess.run(
        ["curl", "-fL", "--retry", "3", "--retry-delay", "1", "-o", str(zip_path), url],
        cwd=str(download_dir),
        check=False,
    )
    if dl.returncode != 0 or not zip_path.exists():
        print("下载失败（可能需要联网或代理）。")
        print(f"你也可以手动从 Releases 下载：{CFST_RELEASES}\n")
        return None

    try:
        _safe_extract_zip(zip_path, download_dir)
    except Exception as e:
        print(f"解压失败：{e}")
        return None

    exe_candidates = list(download_dir.rglob("cfst.exe"))
    if not exe_candidates:
        print("解压完成，但未找到 cfst.exe。")
        return None

    exe = sorted(exe_candidates, key=lambda x: len(str(x)))[0]
    final_exe = download_dir / "cfst.exe"
    if exe.resolve() != final_exe.resolve():
        shutil.copy2(str(exe), str(final_exe))
        exe = final_exe

    print(f"已准备好：{exe}\n")
    return exe


def _find_result_csv_candidates(cfst_exe: Path | None = None) -> list[Path]:
    candidates = [
        REPO_ROOT / "result" / "result.csv",
        REPO_ROOT / "cfst" / "result.csv",
        REPO_ROOT / "result.csv",
    ]
    if cfst_exe is not None:
        candidates.insert(0, cfst_exe.parent / "result.csv")
    return [p for p in candidates if p.exists() and p.is_file()]


def _pick_latest(paths: list[Path]) -> Path | None:
    if not paths:
        return None
    return sorted(paths, key=lambda p: p.stat().st_mtime, reverse=True)[0]


def _archive_result_csv(src_csv: Path) -> Path:
    records_dir = REPO_ROOT / "records"
    records_dir.mkdir(parents=True, exist_ok=True)

    stamp = _now_stamp()
    dst = records_dir / f"result_{stamp}.csv"
    shutil.move(str(src_csv), str(dst))
    return dst


def _read_first_n_ips(csv_path: Path, n: int) -> list[str]:
    ips: list[str] = []
    seen: set[str] = set()
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header_seen = False
        for row in reader:
            if not row:
                continue
            if not header_seen:
                header_seen = True
                continue
            ip_raw = (row[0] or "").strip()
            if not ip_raw or ip_raw in seen:
                continue
            try:
                ipaddress.ip_address(ip_raw)
            except ValueError:
                continue
            ips.append(ip_raw)
            seen.add(ip_raw)
            if len(ips) >= n:
                break
    return ips


@dataclass(frozen=True)
class SubGroup:
    subid: str
    remarks: str


def _open_db(db_path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    return con


def _list_sub_groups(con: sqlite3.Connection) -> list[SubGroup]:
    cur = con.cursor()
    rows = cur.execute("SELECT id, remarks FROM SubItem ORDER BY sort, remarks").fetchall()
    return [SubGroup(subid=str(r["id"]), remarks=str(r["remarks"] or "")) for r in rows]


def _prompt_sub_groups(con: sqlite3.Connection) -> list[SubGroup]:
    all_groups = _list_sub_groups(con)
    if not all_groups:
        print("当前数据库 SubItem 为空，未找到任何订阅组。")
        sys.exit(1)

    def show_groups() -> None:
        print("可用订阅组（SubItem.remarks）：")
        for idx, g in enumerate(all_groups, start=1):
            print(f"  {idx}. {g.remarks}")
        print("")

    show_groups()

    while True:
        raw = _prompt("请输入需要操作的订阅组序号（多个用逗号分隔）", "")
        tokens = [x.strip() for x in raw.replace("，", ",").split(",") if x.strip()]
        if not tokens:
            print("未输入任何序号，请重新输入。\n")
            continue

        picked: list[SubGroup] = []
        invalid: list[str] = []
        seen: set[int] = set()
        for t in tokens:
            try:
                i = int(t)
            except ValueError:
                invalid.append(t)
                continue
            if i < 1 or i > len(all_groups):
                invalid.append(t)
                continue
            if i in seen:
                continue
            seen.add(i)
            picked.append(all_groups[i - 1])

        if invalid:
            print("以下序号无效，请重新输入：")
            for x in invalid:
                print(f"  - {x}")
            print("")
            show_groups()
            continue

        return picked


def _profiles_by_subid(con: sqlite3.Connection, subid: str) -> list[sqlite3.Row]:
    cur = con.cursor()
    return cur.execute("SELECT * FROM ProfileItem WHERE subid = ?", (subid,)).fetchall()


def _pick_template_profile(profiles: list[sqlite3.Row], group_name: str) -> sqlite3.Row:
    if not profiles:
        print(f"订阅组“{group_name}”在 ProfileItem 中未找到任何节点。")
        print("请先在 v2rayN 为该订阅组添加一条有效订阅并更新后，再重新运行本工具。")
        sys.exit(1)

    if len(profiles) == 1:
        return profiles[0]

    print(f"订阅组“{group_name}”找到 {len(profiles)} 条节点数据，请选择用哪条作为克隆模板：")
    for i, r in enumerate(profiles, start=1):
        remarks = (r["remarks"] or "").strip()
        address = (r["address"] or "").strip()
        port = r["port"]
        network = (r["network"] or "").strip()
        stream_security = (r["streamSecurity"] or "").strip()
        print(f"  {i}. remarks={remarks} address={address} port={port} network={network} streamSecurity={stream_security}")

    while True:
        ans = _prompt("请输入序号", "1")
        try:
            idx = int(ans)
        except ValueError:
            print("请输入数字序号。\n")
            continue
        if 1 <= idx <= len(profiles):
            return profiles[idx - 1]
        print("序号超出范围，请重新输入。\n")


def _insert_profile(con: sqlite3.Connection, row_dict: dict) -> None:
    cols = list(row_dict.keys())
    placeholders = ", ".join(["?"] * len(cols))
    sql = f"INSERT INTO ProfileItem ({', '.join(cols)}) VALUES ({placeholders})"
    con.execute(sql, [row_dict[c] for c in cols])


def _clone_profiles_for_group(
    con: sqlite3.Connection,
    group: SubGroup,
    template: sqlite3.Row,
    ips: list[str],
) -> int:
    base_remarks = ((template["remarks"] or "").strip()) or group.remarks or "node"
    template_dict = dict(template)

    cloned = 0
    for i, ip in enumerate(ips, start=1):
        new_row = dict(template_dict)
        new_row["indexId"] = str(uuid.uuid4())
        new_row["remarks"] = f"{base_remarks}-clone{i:02d}"
        new_row["address"] = ip
        new_row["subid"] = group.subid
        _insert_profile(con, new_row)
        cloned += 1
    return cloned


def _run_cfst_and_get_result_csv(cfst_exe: Path) -> Path:
    print(f"开始运行：{cfst_exe}")
    proc = subprocess.run([str(cfst_exe)], cwd=str(cfst_exe.parent))
    if proc.returncode != 0:
        print(f"cfst 运行失败，退出码：{proc.returncode}")
        print("你可以调整 cfst 参数/配置后重试，或先手动生成 result.csv 再选择“使用已有 result.csv”。")
        sys.exit(proc.returncode)

    candidates = _find_result_csv_candidates(cfst_exe=cfst_exe)
    latest = _pick_latest(candidates)
    if latest is not None:
        return latest

    print("未自动找到 result.csv。")
    return _prompt_existing_file("请输入 result.csv 文件路径", str(cfst_exe.parent / "result.csv"))


def main() -> None:
    mode = _prompt_choice(
        "请选择 result.csv 来源：",
        choices={"1": "使用已有的 result.csv", "2": "使用 cfst 工具生成"},
        default_key="1",
    )

    if mode == "1":
        default_csv = str(REPO_ROOT / "result" / "result.csv")
        while True:
            csv_path = _resolve_path(_prompt("请输入 result.csv 文件路径", default_csv))
            if csv_path.exists() and csv_path.is_file():
                break
            print(f"文件不存在：{csv_path}")
            next_step = _prompt_choice(
                "请选择下一步：",
                choices={"1": "重新输入 result.csv 路径", "2": "改用 cfst 工具生成"},
                default_key="1",
            )
            if next_step == "2":
                mode = "2"
                break

    if mode == "2":
        default_cfst = str(REPO_ROOT / "cfst")
        cfst_exe = _prompt_existing_dir_or_exe("请输入 cfst 工具路径（目录或 cfst.exe）", default_cfst)
        csv_path = _run_cfst_and_get_result_csv(cfst_exe)

    archived_csv = _archive_result_csv(csv_path)
    print(f"已归档 result.csv：{archived_csv}")

    ips = _read_first_n_ips(archived_csv, 10)
    if not ips:
        print("未从 result.csv 解析到有效 IP 地址。")
        sys.exit(1)
    if len(ips) < 10:
        print(f"仅解析到 {len(ips)} 条有效 IP，将按实际数量克隆。")

    default_db = str(REPO_ROOT / "guiConfigs" / "guiNDB.db")
    db_path = _prompt_existing_file("请输入 guiNDB.db 数据库文件路径", default_db)

    output_dir = REPO_ROOT / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    output_db = output_dir / "guiNDB.db"
    if output_db.exists():
        output_db = output_dir / f"guiNDB_{_now_stamp()}.db"
    shutil.copy2(str(db_path), str(output_db))
    print(f"已复制数据库到输出路径：{output_db}")

    con = _open_db(output_db)
    try:
        groups = _prompt_sub_groups(con)
        total = 0
        for g in groups:
            profiles = _profiles_by_subid(con, g.subid)
            template = _pick_template_profile(profiles, g.remarks)
            cloned = _clone_profiles_for_group(con, g, template, ips)
            total += cloned
            print(f"订阅组“{g.remarks}”已克隆 {cloned} 条节点。")
        con.commit()
        print(f"完成：共新增 {total} 条节点，输出数据库：{output_db}")
    finally:
        con.close()


if __name__ == "__main__":
    main()
