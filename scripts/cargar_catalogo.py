"""Carga las fichas de catalog/tramites/*.json en DynamoDB (pk CAT).

Uso: python scripts/cargar_catalogo.py --profile baquiano
"""

import argparse
import json
from decimal import Decimal
from pathlib import Path

import boto3

RAIZ = Path(__file__).resolve().parent.parent
REQUERIDOS = ("id", "nombre", "entidad", "requisitos", "pasos", "urlSuit")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=None)
    ap.add_argument("--tabla", default="baquiano")
    ap.add_argument("--region", default="us-east-2")
    args = ap.parse_args()

    tabla = boto3.Session(profile_name=args.profile, region_name=args.region).resource("dynamodb").Table(args.tabla)
    cargadas, omitidas = 0, []
    for archivo in sorted((RAIZ / "catalog" / "tramites").glob("*.json")):
        ficha = json.loads(archivo.read_text(encoding="utf-8"))
        faltan = [k for k in REQUERIDOS if not ficha.get(k)]
        if faltan or "PENDIENTE" in json.dumps(ficha):
            omitidas.append(f"{archivo.name} (incompleta: {', '.join(faltan) or 'campos PENDIENTE'})")
            continue
        # Mismo formato que baquiano.repo.dynamo.guardar_ficha: la ficha va completa en el atributo "ficha".
        tabla.put_item(Item={"pk": "CAT", "sk": ficha["id"], "ficha": json.loads(json.dumps(ficha), parse_float=Decimal)})
        cargadas += 1
    print(f"Fichas cargadas: {cargadas}")
    for o in omitidas:
        print(f"Omitida: {o}")


if __name__ == "__main__":
    main()
