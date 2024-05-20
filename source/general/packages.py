# The license is located in the licenses\Zapzatron_LICENSE path from the top level folder

import importlib.metadata
import os
import urllib.request
import urllib.error
import json
import subprocess
import sys


def install_package(package):
    # print(package)
    command = [sys.executable, "-m", "pip", "install", package, "--no-cache-dir"]
    if os.name == "posix":
        command.insert(0, "sudo")
    t = subprocess.run(command, capture_output=True, text=True, check=True)
    # print(t.stdout)
    # print(t.stderr)


def parse_version(version):
    try:
        version_parser = importlib.import_module("packaging.version").parse
    except ModuleNotFoundError:
        install_package("packaging==23.1")
        version_parser = importlib.import_module("packaging.version").parse

    # print(version_parser)
    # print(version_parser(version))

    return version_parser(version)


def check_package_version(package):
    package_name, package_version = package.split("==")
    with urllib.request.urlopen(f"https://pypi.org/pypi/{package_name}/json") as resp:
        if resp.status == 200:
            checked_version = (json.load(resp))['info']['version']
            # print(checked_version)

            if parse_version(package_version) != parse_version(checked_version):
                print(f"Name: {package_name}; Now: {package_version}; Last: {checked_version}",
                      flush=True)
        else:
            raise Exception(f"Code: {resp.status}; {resp.read()}")


# check_package_version("packaging==23.1")


def check_req_packages(packages, check_version=False):
    # count = 0
    while True:
        # count += 1
        # print(count)
        for package in packages:
            # print(package.split("=="))
            name, version = package.split("==")
            name = name.replace(name[name.find("["):name.find("]") + 1], "")
            # print(name, version)
            try:
                # importlib.reload(pkg_resources)
                # installed_version = pkg_resources.get_distribution(name).version

                # importlib.reload(importlib)
                installed_version = importlib.metadata.version(name)
            except importlib.metadata.PackageNotFoundError:
                print(f"{package} is not installed. I will try to install it automatically.", flush=True)
                install_package(package)
                break

            # print(parse_version(installed_version))
            if parse_version(installed_version) != parse_version(version):
                print(f"Name: {name}; Now: {installed_version}; Need: {version}. Trying to install automatically.",
                      flush=True)
                install_package(package)
                break
        else:
            for package in packages:
                print(f"{package} is ok :)", flush=True)
                if check_version:
                    check_package_version(package)
            return
