"""Root-owned inventory, system identities and service certificates."""

import hashlib
import ipaddress
import json
import os
import pwd
import secrets
import shutil
import ssl
import subprocess
import time
from pathlib import Path

import psutil
from model import require, terminal

STATE = Path("/data/state")
HOMES = Path("/data/homes")
RUN = Path("/run/dts")


def run(*args, data=None):
    subprocess.run(
        args,
        input=data,
        text=True,
        check=True,
        timeout=30,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def tls(host):
    """Create a local signing CA and a renewable host certificate."""
    ca = STATE / "ca.crt"
    key = STATE / "ca.key"
    pem = STATE / "server.crt"
    private = STATE / "server.key"
    name = STATE / "host"
    if not ca.exists():
        run(
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:3072",
            "-nodes",
            "-subj",
            "/CN=DTS " + secrets.token_hex(6),
            "-days",
            "3650",
            "-addext",
            "basicConstraints=critical,CA:TRUE,pathlen:0",
            "-addext",
            "keyUsage=critical,keyCertSign,cRLSign",
            "-out",
            ca,
            "-keyout",
            key,
        )
    if not (
        pem.exists()
        and name.exists()
        and name.read_text() == host
        and subprocess.call(
            ["openssl", "x509", "-checkend", "2592000", "-noout", "-in", pem],
            stdout=subprocess.DEVNULL,
        )
        == 0
    ):
        try:
            ipaddress.IPv4Address(host)
            san = "IP:" + host
        except ValueError:
            san = "DNS:" + host
        req = STATE / "server.csr"
        run(
            "openssl",
            "req",
            "-new",
            "-newkey",
            "rsa:3072",
            "-nodes",
            "-subj",
            "/CN=" + host[:64],
            "-keyout",
            private,
            "-out",
            req,
            "-addext",
            "subjectAltName=" + san,
            "-addext",
            "extendedKeyUsage=serverAuth",
            "-addext",
            "basicConstraints=critical,CA:FALSE",
        )
        run(
            "openssl",
            "x509",
            "-req",
            "-in",
            req,
            "-CA",
            ca,
            "-CAkey",
            key,
            "-days",
            "365",
            "-copy_extensions",
            "copy",
            "-out",
            pem,
        )
        name.write_text(host)
    for src in (pem, private):
        dst = RUN / src.name
        shutil.copyfile(src, dst)
        shutil.chown(dst, "root", "xrdp")
        dst.chmod(0o640)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(pem, private)
    return ctx, hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem.read_text())).hexdigest()


def stop_account(user, uid):
    run("usermod", "-L", user)
    for attempt in range(50):
        procs = [
            p
            for p in psutil.process_iter(["uids", "status"])
            if p.info["uids"]
            and p.info["uids"].real == uid
            and p.info["status"] != psutil.STATUS_ZOMBIE
        ]
        if not procs:
            return
        for proc in procs:
            try:
                proc.terminate() if attempt < 25 else proc.kill()
            except psutil.NoSuchProcess:
                pass
        time.sleep(0.2)
    raise RuntimeError("Session still running")


class Store:
    def __init__(self, seeds):
        STATE.mkdir(exist_ok=True, mode=0o700)
        STATE.chmod(0o700)
        for path in (HOMES, RUN):
            path.mkdir(exist_ok=True)
            path.chmod(0o711)
        self.file = STATE / "inventory.json"
        self.data = (
            json.loads(self.file.read_text())
            if self.file.exists()
            else dict(next_uid=20000, token_hash=None, accounts={})
        )
        self.accounts = self.data["accounts"]
        if not self.file.exists():
            for seed in seeds:
                self.add(seed, None, persist=False)
            self.save()
        else:
            for user, account in self.accounts.items():
                require(terminal(account["config"])["username"] == user, "Bad inventory")
                self.provision(user, account)
        self.save()

    def save(self):
        tmp = self.file.with_suffix(".tmp")
        with tmp.open("w") as f:
            json.dump(self.data, f)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(self.file)

    def provision(self, user, account):
        uid = account["uid"]
        home = HOMES / str(uid)
        try:
            entry = pwd.getpwnam(user)
            require(entry.pw_uid == uid and entry.pw_dir == str(home), "Reserved username")
        except KeyError:
            run(
                "useradd",
                "-M",
                "-u",
                str(uid),
                "-g",
                "terminals",
                "-G",
                "terminals",
                "-d",
                home,
                "-s",
                "/bin/sh",
                user,
            )
        for folder in (home, RUN / f"u{uid}"):
            folder.mkdir(exist_ok=True)
            folder.chmod(0o700)
            os.chown(folder, uid, pwd.getpwnam(user).pw_gid)
        run("chpasswd", "-e", data=user + ":" + account["hash"] + "\n")

    def password(self, user, password):
        require(
            isinstance(password, str)
            and 12 <= len(password) <= 128
            and password.isprintable()
            and len(password.encode()) <= 128,
            "Use 12–128 printable bytes",
        )
        run("chpasswd", data=user + ":" + password + "\n")
        line = next(
            s for s in Path("/etc/shadow").read_text().splitlines() if s.startswith(user + ":")
        )
        self.accounts[user]["hash"] = line.split(":")[1]

    def add(self, cfg, password, persist=True):
        user = cfg["username"]
        require(
            user not in self.accounts and user not in {p.pw_name for p in pwd.getpwall()},
            "Username in use or reserved",
        )
        uid = self.data["next_uid"]
        self.data["next_uid"] += 1
        account = dict(uid=uid, config=cfg, hash="!", last_connected=None)
        self.provision(user, account)
        self.accounts[user] = account
        try:
            if persist:
                self.password(user, password)
                self.save()
        except Exception:
            self.remove(user)
            self.save()
            raise

    def remove(self, user, clear=False):
        account = self.accounts[user]
        uid = account["uid"]
        stop_account(user, uid)
        for path in (HOMES / str(uid), RUN / f"u{uid}"):
            if path.exists():
                shutil.rmtree(path)
        if clear:
            self.provision(user, account)
        else:
            run("userdel", user)
            del self.accounts[user]

    def rotate(self):
        token = secrets.token_urlsafe(32)
        self.data["token_hash"] = hashlib.sha256(token.encode()).hexdigest()
        self.save()
        return token
