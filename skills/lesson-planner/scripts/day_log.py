"""Total known label data by meal. Never turn an unrecorded nutrient into zero."""
import json
import sys
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
from lesson_plan import amount, portion

NUTRIENTS=('protein_g','carb_g','fat_g','sodium_mg','energy_kJ','energy_kcal')


def report(meals):
    if not meals: raise ValueError('Specify the meal slots under review')
    def subtotal(rows):
        missing=[]
        totals={}
        for code in NUTRIENTS:
            total=Decimal(0)
            for row in rows:
                label=row['label']
                eaten,base=portion(row)
                if label.get(code) is None:
                    missing.append([row['name'],code])
                    continue
                x=amount(label[code],True)
                if code in ('fat_g','carb_g','protein_g') and label['unit']=='g' and x>amount(label['quantity']):
                    raise ValueError('Nutrient exceeds total mass')
                total+=x*eaten/base
            totals[code]=None if not rows or any(m[1]==code for m in missing) else str(
                total.quantize(Decimal('.01'),rounding=ROUND_HALF_UP))
        return dict(totals=totals,missing=missing)
    empty=[key for key,rows in meals.items() if not rows]
    combined=subtotal([row for rows in meals.values() for row in rows])
    return dict(meals={name:subtotal(rows) for name,rows in meals.items()},unrecorded=empty,
                recorded_only=combined,scope='recorded items only')


if __name__=='__main__':
    print(json.dumps(report(json.loads(Path(sys.argv[1]).read_text('utf-8-sig'))),
                     ensure_ascii=False))
