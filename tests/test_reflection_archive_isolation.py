"""Regression fixtures only; no model or training is executed."""
import ast
import json
import subprocess
import sys
from pathlib import Path
from typing import Sequence, Iterable, List, Tuple, Dict, Any
import os
from tools.reflection_archive_isolation import is_reflection_control_file, is_reflection_control_path

ROOT=Path(__file__).resolve().parents[1]

def test_path_boundary_and_alias(tmp_path):
    held=tmp_path/"EYE/generated/GOD_DIALOGUES/reflection-raw/entry.json"
    held.parent.mkdir(parents=True)
    held.write_text("quarantinedpayloadsentinel")
    alias=tmp_path/"renamed.json"
    alias.symlink_to(held)
    assert is_reflection_control_file(alias)
    assert is_reflection_control_path("EYE/GENERATED/God_Dialogues/entry.json")
    assert not is_reflection_control_file(tmp_path/"ordinary.json")

def test_historical_jgpt_corpus_reader(tmp_path):
    # Execute the existing loader functions from source without importing torch
    # or launching the historical executable/trainer.
    code=ast.parse((ROOT/"src/genesis/JGPT.py").read_text())
    names={"read_textish_file","iter_live_files","load_code_corpus"}
    funcs=[n for n in code.body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert {n.name for n in funcs}==names
    ns=dict(globals())
    exec(compile(ast.Module(body=funcs,type_ignores=[]),"JGPT-loader-only","exec"),ns)
    held=tmp_path/"EYE/generated/GOD_DIALOGUES/record.json"
    held.parent.mkdir(parents=True)
    held.write_text('{"marker":"quarantinedpayloadsentinel"}')
    ordinary=tmp_path/"ordinary.json"
    ordinary.write_text('{"marker":"ordinarypayloadsentinel"}')
    corpus,meta=ns["load_code_corpus"]([tmp_path],[".json"],100,10000)
    assert b"ordinarypayloadsentinel" in corpus
    assert b"quarantinedpayloadsentinel" not in corpus
    assert ns["read_textish_file"](held,10000)==""
    assert meta["files"]==1

def test_connection_versions_never_read_held_json(tmp_path):
    root=tmp_path/"source"
    root.mkdir()
    for i in range(4):
        (root/f"ordinary{i}.json").write_text(json.dumps({"title":"ordinary","operation":"measure","value":i,"target":"model"}))
    held=root/"EYE/generated/GOD_DIALOGUES/reflection-raw/held.json"
    held.parent.mkdir(parents=True)
    held.write_text("quarantinedpayloadsentinel invalid JSON")
    for ver in ("0_1","0_2","0_2_1"):
        out=tmp_path/f"result-{ver}.json"
        subprocess.run([sys.executable,str(ROOT/"tools/connection"/f"janus_connection_full_registry_discovery_v{ver}.py"),
                       "--repo-root",str(root),"--out",str(out)],check=True,timeout=30)
        raw=out.read_text()
        data=json.loads(raw)
        assert data["corpus"]["held_reflection_exclusion_count"]==1
        assert data["corpus"]["total_json_accounted"]==5
        assert data["corpus"]["json_files_seen"]==4
        assert "quarantinedpayloadsentinel" not in raw
        assert "GOD_DIALOGUES" not in raw


def test_fresco_explicit_and_recursive_sources(tmp_path):
    # Isolate source selection, not GPU/image generation.
    import dataclasses
    import hashlib
    import pytest
    code=ast.parse((ROOT/"modules/fresco_forge/forge.py").read_text())
    selected=[n for n in code.body if isinstance(n,ast.FunctionDef) and n.name in {"canonicalize_json","sha256_bytes","collect_candidates"}]
    ns=dict(globals(),hashlib=hashlib,Candidate=lambda *a:a)
    exec(compile(ast.Module(body=selected,type_ignores=[]),"fresco-selector-only","exec"),ns)
    held=tmp_path/"registry/GOD_DIALOGUES/held.json"
    held.parent.mkdir(parents=True)
    held.write_text('{"marker":"quarantinedpayloadsentinel"}')
    ordinary=tmp_path/"registry/ordinary.json"
    ordinary.write_text('{"marker":"ordinarypayloadsentinel"}')
    candidates=ns["collect_candidates"](tmp_path,["registry"],tmp_path/"out",set())
    assert len(candidates)==1
    assert "ordinarypayloadsentinel" in candidates[0][2]
    with pytest.raises(SystemExit,match="HELD_REFLECTION_SOURCE_FORBIDDEN"):
        ns["collect_candidates"](tmp_path,["registry"],tmp_path/"out",set(),["registry/GOD_DIALOGUES/held.json"])


def test_site_curator_filters_before_any_read(tmp_path, monkeypatch):
    import importlib.util
    spec=importlib.util.spec_from_file_location("test_site_curator",ROOT/"research/site/janus_site_curator.py")
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    held=tmp_path/"EYE/generated/GOD_DIALOGUES/held.json"
    held.parent.mkdir(parents=True)
    held.write_text('{"marker":"quarantinedpayloadsentinel"}')
    (tmp_path/"ordinary.json").write_text('{}')
    monkeypatch.setattr(m,"ROOT",tmp_path)
    monkeypatch.setattr(m,"git",lambda *args: "@@"+"a"*40+"\t2026-12-26T00:00:00Z\nEYE/generated/GOD_DIALOGUES/held.json\nordinary.json")
    policy={"inputs":{"lookback_commits":1,"public_paths":["."],"extensions":[".json"],"maximum_candidate_files":2},"exclusions":{"path_contains":[]}}
    assert [row[0] for row in m.latest_paths(policy)]==["ordinary.json"]
