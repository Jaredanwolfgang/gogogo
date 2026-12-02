"""本地账号仓库：加盐密码哈希、文件锁及可撤销的逐局战绩账本。"""
from contextlib import contextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
from tempfile import NamedTemporaryFile

from .model import GameError


class AccountRepository:
    iterations = 260000

    def __init__(self, path=None):
        self.path = Path(path or os.environ.get("GOGOGO_ACCOUNTS", "~/.gogogo/accounts.json")).expanduser()

    @contextmanager
    def _locked(self):
        """两个本地客户端共享账号文件时，串行执行整个读改写事务。"""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(str(self.path) + ".lock", "a+b") as lock:
                if os.name == "nt":
                    import msvcrt
                    lock.seek(0)
                    lock.write(b"0")
                    lock.flush()
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    if os.name == "nt":
                        lock.seek(0)
                        msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise GameError(f"账号文件操作失败：{error}") from error

    def _read(self):
        if not self.path.exists():
            return {"version": 1, "users": {}, "matches": {}}
        with self.path.open(encoding="utf-8") as stream:
            data = json.load(stream)
        if (type(data) is not dict or data.get("version") != 1
                or not isinstance(data.get("users"), dict) or not isinstance(data.get("matches"), dict)):
            raise GameError("账号文件损坏，未覆盖原文件。")
        return data

    def _write(self, data):
        name = None
        try:
            with NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent,
                                    prefix=".accounts-", delete=False) as stream:
                name = stream.name
                json.dump(data, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
        finally:
            if name and os.path.exists(name):
                os.unlink(name)

    @staticmethod
    def username(value):
        if type(value) is not str or re.fullmatch(r"[\w.-]{1,24}", value) is None:
            raise GameError("用户名须为 1～24 个文字、数字、下划线、点或短横线。")
        return value

    def register(self, username, password):
        self.username(username)
        if type(password) is not str or not 6 <= len(password) <= 128:
            raise GameError("密码长度须为 6～128 个字符。")
        salt = secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), self.iterations).hex()
        with self._locked():
            data = self._read()
            if username in data["users"]:
                raise GameError("该用户名已注册。")
            data["users"][username] = {"salt": salt, "hash": digest, "iterations": self.iterations}
            self._write(data)
        return username

    def login(self, username, password):
        self.username(username)
        if type(password) is not str or len(password) > 128:
            raise GameError("用户名或密码不正确。")
        with self._locked():
            user = self._read()["users"].get(username)
        if user is None:
            raise GameError("用户名或密码不正确。")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(user["salt"]), user["iterations"]).hex()
        if not hmac.compare_digest(digest, user["hash"]):
            raise GameError("用户名或密码不正确。")
        return username

    def stats(self, username):
        if username is None:
            return 0, 0
        with self._locked():
            results = [entry[username] for entry in self._read()["matches"].values() if username in entry]
        return len(results), sum(results)

    def settle(self, game_id, participants, winner, finished=True):
        """按游戏 ID 幂等更新；悔棋撤销已记战绩，重下后可重新结算。"""
        with self._locked():
            data = self._read()
            entry = data["matches"].get(game_id, {}).copy()
            for color, username in participants.items():
                if username not in data["users"]:
                    raise GameError("结算账号不存在。")
                if finished:
                    entry[username] = winner == color
                else:
                    entry.pop(username, None)
            if entry:
                data["matches"][game_id] = entry
            else:
                data["matches"].pop(game_id, None)
            self._write(data)
