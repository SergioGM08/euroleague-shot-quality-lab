"""Genera las respuestas guardadas de las 10 preguntas de ejemplo del asistente (D25), en español e inglés.

Se ejecuta una sola vez (o cuando cambien los datos) con la clave de Sergio; cuesta menos de 1 dólar.
Las respuestas se guardan en app/data/asistente_ejemplos.json y la app las enseña gratis a cualquiera.

Uso (desde la carpeta del proyecto):
    Windows:  .venv\\Scripts\\python scripts\\build_examples.py
    Linux:    .venv/bin/python scripts/build_examples.py
La clave se pide por pantalla sin mostrarla (o se lee de la variable ANTHROPIC_API_KEY). No se guarda.
Opciones: --solo esquina,aro  (regenera solo esas preguntas y conserva las demás)
"""
import argparse
import getpass
import json
import os
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import scout  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo", default="", help="ids separados por comas (por defecto, todas)")
    args = ap.parse_args()
    key = os.environ.get("ANTHROPIC_API_KEY") or getpass.getpass("Clave de Anthropic (no se muestra): ")
    client = scout.make_client(key.strip())
    only = {s for s in args.solo.split(",") if s}
    data = json.loads(scout.EXAMPLES_FILE.read_text(encoding="utf-8")) if scout.EXAMPLES_FILE.exists() else {}
    out = data.get("respuestas", {})
    total = 0.0
    for k, q_es, q_en in scout.EXAMPLES:
        if only and k not in only:
            continue
        out[k] = {}
        for lang, q in (("es", q_es), ("en", q_en)):
            ans = scout.ask(client, q, lang)
            if ans.text in ("refusal", "too_many_rounds"):
                print(f"  {k} [{lang}]: sin respuesta ({ans.text}); se deja vacía")
                continue
            total += ans.cost_usd
            out[k][lang] = {"text": ans.text, "calls": [list(c) for c in ans.calls], "fecha": date.today().isoformat(),
                            "input_tokens": ans.input_tokens, "output_tokens": ans.output_tokens}
            print(f"  {k} [{lang}]: {len(ans.calls)} búsquedas, {100 * ans.cost_usd:.1f} céntimos")
    scout.EXAMPLES_FILE.write_text(json.dumps({"modelo": scout.MODEL, "respuestas": out}, ensure_ascii=False, indent=1),
                                   encoding="utf-8")
    print(f"Guardado {scout.EXAMPLES_FILE}. Coste total: {total:.2f} dólares.")


if __name__ == "__main__":
    main()
