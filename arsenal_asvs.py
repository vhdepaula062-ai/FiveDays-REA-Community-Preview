"""OWASP ASVS 5.0.0 (CC BY-SA 4.0) checklist and evidence mapping engine.

The ASVS requirement data is bundled unmodified from the official release
(OWASP/ASVS v5.0.0_release). The mapping to tool evidence and the status
calculation are original FiveDays REA code and are not an OWASP certification.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

BASE = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
MEIPASS = Path(getattr(sys, "_MEIPASS", BASE)) if getattr(sys, "frozen", False) else BASE
ASVS_RELEASE = "5.0.0"
ASVS_FILE = "OWASP_Application_Security_Verification_Standard_5.0.0_en.flat.json"
ATTRIBUTION = (
    "OWASP Application Security Verification Standard 5.0.0 — OWASP Foundation — "
    "licenca CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/). "
    "Dados de requisitos nao modificados; mapeamento e status gerados pelo FiveDays REA."
)
ATTRIBUTION_SHORT = "OWASP ASVS 5.0.0 (c) OWASP Foundation, CC BY-SA 4.0; dados nao modificados, mapeamento FiveDays REA."

# Categories emitted by the bundled original Semgrep rules -> ASVS 5.0.0 requirement IDs.
CATEGORY_ASVS = {
    "injection": ("V1.2.4", "V1.2.5"),
    "xss": ("V3.2.2", "V1.2.1", "V1.2.3"),
    "code-execution": ("V1.3.2",),
    "deserialization": ("V1.5.2",),
    "crypto": ("V11.4.1",),
    "random": ("V11.5.1",),
    "tls": ("V12.3.2", "V12.2.1"),
    "path-traversal": ("V5.3.2",),
    "secrets": ("V13.3.1",),
    "debug": ("V13.4.2",),
    "template-injection": ("V1.3.7",),
}

# Which requirements get "partial evidence" when a scanner ran cleanly.
SEMGREP_COVERED = tuple(sorted({rid for ids in CATEGORY_ASVS.values() for rid in ids}))
GITLEAKS_COVERED = ("V13.3.1",)
DEPENDABOT_COVERED = ("V15.2.1", "V15.1.2")

TOOL_LABEL = {
    "semgrep": "Semgrep",
    "gitleaks": "Gitleaks",
    "dependabot": "Dependabot",
    "pytest": "Pytest",
}

_CACHE = None


def _asvs_path():
    candidates = (
        MEIPASS / "tool-data" / "asvs" / ASVS_FILE,
        BASE / "tool-data" / "asvs" / ASVS_FILE,
        Path(__file__).resolve().parent / "tool-data" / "asvs" / ASVS_FILE,
    )
    for path in candidates:
        if path.is_file():
            return path
    return None


def available():
    return _asvs_path() is not None


def _sort_key(rid):
    # Natural sort: V1.2.4 -> (1, 2, 4); non-numeric pieces sort after numeric ones.
    parts = []
    for chunk in rid.replace("V", "", 1).split("."):
        try:
            parts.append((0, int(chunk)))
        except ValueError:
            parts.append((1, chunk))
    return tuple(parts)


def load():
    """Return (requirements, chapters) from the bundled ASVS 5.0.0 data."""
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    path = _asvs_path()
    if path is None:
        raise ValueError("Dados do OWASP ASVS 5.0.0 ausentes no pacote.")
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = []
    chapters = {}
    for item in raw.get("requirements", []):
        rid = item.get("req_id")
        if not isinstance(rid, str) or not rid.startswith("V"):
            continue
        try:
            level = int(item.get("L"))
        except (TypeError, ValueError):
            level = 3
        row = {
            "req_id": rid,
            "chapter_id": item.get("chapter_id", ""),
            "chapter_name": item.get("chapter_name", ""),
            "section_id": item.get("section_id", ""),
            "section_name": item.get("section_name", ""),
            "level": level,
            "description": item.get("req_description", ""),
        }
        rows.append(row)
        chapters.setdefault(row["chapter_id"], row["chapter_name"])
    rows.sort(key=lambda r: _sort_key(r["req_id"]))
    if not rows:
        raise ValueError("Base ASVS vazia ou invalida.")
    _CACHE = (rows, chapters)
    return _CACHE


def _chapter_sort(chapter_id):
    try:
        return int(str(chapter_id).lstrip("V"))
    except ValueError:
        return 999


def status_for_reports(results):
    """Compute ASVS checklist status from a dict of tool results.

    results: {tool_id: {status, findings, summary, engine, ...}}
    """
    requirements, chapters = load()
    known = {r["req_id"] for r in requirements}
    alerts = {}
    coverage = {}
    tools_ok = []
    for tool in ("semgrep", "gitleaks", "dependabot", "pytest"):
        result = results.get(tool)
        if not isinstance(result, dict) or result.get("status") != "ok":
            continue
        tools_ok.append(tool)
        assessed = result.get("assessed", True) is True
        for finding in result.get("findings") or []:
            ids = [x for x in (finding.get("asvs") or []) if x in known]
            for rid in ids:
                alerts.setdefault(rid, []).append({
                    "tool": tool,
                    "rule": finding.get("rule"),
                    "file": finding.get("file"),
                    "line": finding.get("line"),
                    "message": finding.get("message"),
                    "severity": finding.get("severity"),
                })
        if tool == "semgrep":
            ids = SEMGREP_COVERED
        elif tool == "gitleaks":
            ids = GITLEAKS_COVERED
        elif tool == "dependabot":
            ids = DEPENDABOT_COVERED
        else:
            ids = ()
        if assessed:
            for rid in ids:
                if rid in known:
                    coverage.setdefault(rid, []).append(tool)

    def tool_note(tool):
        if tool == "semgrep":
            return "Semgrep sem achados nas regras mapeadas (cobertura parcial de SAST)."
        if tool == "gitleaks":
            return "Gitleaks sem segredos detectados no alvo."
        if tool == "dependabot":
            engine = (results.get("dependabot") or {}).get("engine") or "osv-native"
            if engine == "dependabot-core":
                return "Dependabot Core sem atualizacoes de seguranca pendentes no job executado."
            return "Auditoria OSV sem vulnerabilidades conhecidas nos componentes identificados."
        return ""

    rows = []
    for req in requirements:
        rid = req["req_id"]
        row = dict(req)
        if rid in alerts:
            row["status"] = "alerta"
            row["tools"] = sorted({a["tool"] for a in alerts[rid]})
            row["findings"] = alerts[rid][:6]
            row["note"] = "Achado de ferramenta mapeado para este requisito; requer verificacao manual."
        elif rid in coverage:
            row["status"] = "evidencia_parcial"
            row["tools"] = sorted(set(coverage[rid]))
            row["findings"] = []
            row["note"] = " ".join(tool_note(t) for t in row["tools"])
        else:
            row["status"] = "nao_verificado"
            row["tools"] = []
            row["findings"] = []
            row["note"] = "Sem evidencia de ferramenta nesta execucao."
        rows.append(row)

    level_stats = {}
    for level in (1, 2, 3):
        subset = [r for r in rows if r["level"] <= level]
        level_stats["L%d" % level] = {
            "total": len(subset),
            "alerta": sum(1 for r in subset if r["status"] == "alerta"),
            "evidencia_parcial": sum(1 for r in subset if r["status"] == "evidencia_parcial"),
            "nao_verificado": sum(1 for r in subset if r["status"] == "nao_verificado"),
        }
    chapter_rows = []
    for chapter_id in sorted(chapters, key=_chapter_sort):
        subset = [r for r in rows if r["chapter_id"] == chapter_id]
        chapter_rows.append({
            "chapter_id": chapter_id,
            "chapter_name": chapters[chapter_id],
            "total": len(subset),
            "alerta": sum(1 for r in subset if r["status"] == "alerta"),
            "evidencia_parcial": sum(1 for r in subset if r["status"] == "evidencia_parcial"),
            "nao_verificado": sum(1 for r in subset if r["status"] == "nao_verificado"),
        })
    alert_rows = [
        {
            "req_id": r["req_id"],
            "level": r["level"],
            "chapter_id": r["chapter_id"],
            "chapter_name": r["chapter_name"],
            "description": r["description"],
            "tools": r["tools"],
            "findings": r["findings"],
        }
        for r in rows if r["status"] == "alerta"
    ]
    test_evidence = None
    pytest_result = results.get("pytest")
    if isinstance(pytest_result, dict):
        summary = pytest_result.get("summary") or {}
        test_evidence = {
            "status": pytest_result.get("status"),
            "passed": summary.get("passed", 0),
            "failed": summary.get("failed", 0),
            "errors": summary.get("errors", 0),
            "skipped": summary.get("skipped", 0),
            "total": summary.get("tests", 0),
            "note": "Testes nao alteram automaticamente o status ASVS; sao evidencia complementar de verificacao.",
        }
    return {
        "standard": "OWASP ASVS",
        "version": ASVS_RELEASE,
        "attribution": ATTRIBUTION,
        "total_requirements": len(rows),
        "counts": {
            "alerta": sum(1 for r in rows if r["status"] == "alerta"),
            "evidencia_parcial": sum(1 for r in rows if r["status"] == "evidencia_parcial"),
            "nao_verificado": sum(1 for r in rows if r["status"] == "nao_verificado"),
        },
        "levels": level_stats,
        "chapters": chapter_rows,
        "alerts": alert_rows,
        "test_evidence": test_evidence,
        "tools_ok": tools_ok,
        "note": (
            "Resultado parcial e informativo: ferramentas cobrem apenas parte dos requisitos ASVS. "
            "'evidencia_parcial' significa que a ferramenta rodou sem achados nas regras mapeadas, "
            "nao prova de conformidade. 'nao_verificado' exige revisao manual ou outras evidencias."
        ),
        "requirements": rows,
    }


def filter_requirements(level=None, chapter=None, query=None):
    """Filter the bundled ASVS checklist for the catalog/query endpoint."""
    requirements, chapters = load()
    level = None if level in (None, "", 0, "0") else int(level)
    chapter = (chapter or "").strip().upper() or None
    query = (query or "").strip().casefold()[:120] or None
    out = []
    for req in requirements:
        if level is not None and req["level"] != level:
            continue
        if chapter is not None and req["chapter_id"].upper() != chapter and req["section_id"].upper() != chapter:
            continue
        if query is not None and query not in req["description"].casefold() and query not in req["section_name"].casefold():
            continue
        out.append(dict(req))
    return {
        "standard": "OWASP ASVS",
        "version": ASVS_RELEASE,
        "license": "CC-BY-SA-4.0",
        "attribution": ATTRIBUTION,
        "source": "https://github.com/OWASP/ASVS/releases/tag/v5.0.0_release",
        "chapters": [{"chapter_id": k, "chapter_name": v} for k, v in sorted(chapters.items(), key=lambda kv: _chapter_sort(kv[0]))],
        "total_requirements": len(requirements),
        "returned": len(out),
        "requirements": out,
    }


def summarize(asvs):
    """Compact summary for chat responses (drops the 345-row checklist)."""
    if not isinstance(asvs, dict):
        return None
    keep = {k: asvs.get(k) for k in ("standard", "version", "attribution", "total_requirements", "counts", "levels", "chapters", "test_evidence", "tools_ok", "note")}
    keep["alerts"] = (asvs.get("alerts") or [])[:25]
    keep["alerts_truncated"] = len(asvs.get("alerts") or []) > 25
    return keep


def render_markdown(report):
    """Full human-readable report including the ASVS checklist and attribution."""
    lines = []
    target = report.get("target") or {}
    lines.append("# FiveDays REA — Relatório do Arsenal de Segurança")
    lines.append("")
    lines.append("- Gerado em: " + str(report.get("generated_at", "")))
    lines.append("- Alvo: " + str(target.get("name", "alvo")) + " (" + str(target.get("kind", "pasta")) + ")")
    lines.append("- Escopo: execução local autorizada; caminhos relativos ao alvo; segredos nunca são exibidos.")
    lines.append("")
    lines.append("## Ferramentas")
    for tool in report.get("tools_requested") or []:
        result = (report.get("results") or {}).get(tool) or {}
        title = TOOL_LABEL.get(tool, tool) if tool != "asvs" else "OWASP ASVS"
        status = result.get("status", "nao_executado")
        extra = ""
        if tool != "asvs":
            total = result.get("total", len(result.get("findings") or []))
            extra = " — %s achado(s)" % total
            if result.get("engine"):
                extra += " — motor %s" % result["engine"]
            if result.get("version"):
                extra += " %s" % result["version"]
            if result.get("error"):
                extra += " — erro: %s" % result["error"]
        lines.append("- **%s**: %s%s" % (title, status, extra))
    lines.append("")
    lines.append("## Achados")
    any_finding = False
    for tool in report.get("tools_requested") or []:
        result = (report.get("results") or {}).get(tool) or {}
        if tool == "asvs" or not result.get("findings"):
            continue
        any_finding = True
        lines.append("")
        lines.append("### " + TOOL_LABEL.get(tool, tool))
        for f in result["findings"]:
            loc = f.get("file") or ""
            if f.get("line"):
                loc += ":%s" % f["line"]
            lines.append("- [%s] `%s` %s — %s" % (str(f.get("severity") or "info").upper(), f.get("rule") or "", loc, f.get("message") or ""))
            if f.get("asvs"):
                lines.append("  - ASVS: " + ", ".join(f["asvs"]))
    if not any_finding:
        lines.append("Nenhum achado retornado pelas ferramentas executadas (ver limites abaixo).")
    lines.append("")
    lines.append("## Limites e observações")
    for limit in report.get("limits") or []:
        lines.append("- " + str(limit))
    asvs = report.get("asvs")
    if isinstance(asvs, dict):
        lines.append("")
        lines.append("## OWASP ASVS 5.0.0 — cobertura parcial")
        lines.append("")
        lines.append(asvs.get("note", ""))
        lines.append("")
        lines.append("| Nível | Requisitos | Alerta | Evidência parcial | Não verificado |")
        lines.append("|---|---|---|---|---|")
        for key in ("L1", "L2", "L3"):
            row = (asvs.get("levels") or {}).get(key) or {}
            lines.append("| %s | %s | %s | %s | %s |" % (key, row.get("total", 0), row.get("alerta", 0), row.get("evidencia_parcial", 0), row.get("nao_verificado", 0)))
        if asvs.get("alerts"):
            lines.append("")
            lines.append("### Requisitos com alerta")
            for alert in asvs["alerts"]:
                lines.append("- **%s (L%s)** %s — %s" % (alert["req_id"], alert["level"], alert["chapter_name"], alert["description"]))
                for f in alert.get("findings") or []:
                    loc = (f.get("file") or "") + ((":" + str(f["line"])) if f.get("line") else "")
                    lines.append("  - %s `%s` %s" % (f.get("tool"), f.get("rule"), loc))
        lines.append("")
        lines.append("### Checklist completo")
        lines.append("")
        for req in asvs.get("requirements") or []:
            lines.append("- [%s] **%s** (L%s) %s — %s" % (req["status"], req["req_id"], req["level"], req["chapter_name"], req["description"]))
            if req.get("note"):
                lines.append("  - " + req["note"])
        lines.append("")
        lines.append("Atribuição: " + asvs.get("attribution", ATTRIBUTION))
    lines.append("")
    lines.append("_Gerado pelo FiveDays REA R36. Não é certificação OWASP ASVS nem prova de ausência de vulnerabilidades._")
    return "\n".join(lines)
