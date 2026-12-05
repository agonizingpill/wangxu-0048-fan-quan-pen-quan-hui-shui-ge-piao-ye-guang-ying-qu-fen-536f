"""Draw a per-shift stop-water survey of shadow calls and estimate their leaf share."""
import bisect
from hashlib import sha256
from pydantic import BaseModel
from core.errors import DomainError
from domain.alerts import alert,current
from domain.circuits import Ref,cell,circuit

SLOTS=4
CONFIDENT_FLOOR=0.05


class SurveyInput(BaseModel):
    period_code:Ref


class PhotoInput(BaseModel):
    cell_code:Ref
    physical_marker:Ref
    no_flow_ref:Ref
    photograph_ref:Ref
    water_absent:bool
    leaves_visible:bool


def default_seed(survey_code):
    """Both operators on one shift derive the same draw before either commits it."""
    return sha256(f"shift:{survey_code}".encode()).hexdigest()[:16]


def uniform(keyword,seed):
    die=sha256(f"{seed}:{keyword}".encode()).digest()
    return int.from_bytes(die[:8],"big")/2**64


def difficulty(probabilities):
    """How little confidence the optical model has in its own leaf/shadow call."""
    scores=[max(0.0,min(1.0,float(value))) for value in probabilities.values()]
    return min(0.5,1.0-max(scores)) if scores else 0.5


def allocate(priorities,picks):
    """Hardest cells become certainties; the rest keep a positive chance."""
    if picks>=len(priorities):
        return [1.0]*len(priorities)
    probs=[0.0]*len(priorities)
    active=set(range(len(priorities)))
    left=float(picks)
    while active:
        total=sum(priorities[index] for index in active)
        share={index:left*priorities[index]/total for index in active}
        capped=[index for index in active if share[index]>1]
        if not capped:
            for index in active:
                probs[index]=share[index]
            break
        for index in capped:
            probs[index]=1.0
            active.remove(index)
            left-=1
    return probs


def draw(cells,probs,seed):
    """Systematic PPS: exactly `picks` distinct cells, each cell i with pi_i == probs[i]."""
    total=sum(probs)
    picks=int(round(total))
    if picks<1 or picks>len(cells):
        raise DomainError(422,"Survey draw needs one slot per selected cell")
    start=uniform("start",seed)
    edges=[]
    running=0.0
    for prob in probs:
        running+=prob
        edges.append(running)
    chosen=[]
    for step in range(picks):
        point=start+step
        if point>=edges[-1]:
            point-=edges[-1]
        index=bisect.bisect_right(edges,point)
        if index>=len(cells):
            raise DomainError(422,"Survey draw fell outside its cells")
        if cells[index] in chosen:
            index=next(spot for spot,row in enumerate(cells) if row not in chosen)
        chosen.append(cells[index])
    return chosen


def summarize(samples,population):
    """Hajek ratio over cells: one photograph speaks only for its own cell."""
    if not samples:
        raise DomainError(409,"This shift survey has no sampled cell")
    weight=sum(1/sample["inclusion_prob"] for sample in samples)
    missing=[sample for sample in samples if sample["leaves_visible"] is None]
    def as_fraction(value):
        return sum(((sample["leaves_visible"] if sample["leaves_visible"] is not None else value)
                    /sample["inclusion_prob"]) for sample in samples)/weight
    if not missing:
        return {"status":"settled","population_cells":population,
                "cells_sampled":len(samples),"cells_missing":0,
                "estimate":as_fraction(False),"cells_with_leaves":as_fraction(False)*population}
    low,high=as_fraction(False),as_fraction(True)
    return {"status":"provisional","population_cells":population,
            "cells_sampled":len(samples),"cells_missing":len(missing),
            "estimate_if_missing_leaf":high,"estimate_if_missing_no_leaf":low,
            "cells_if_missing_leaf":high*population,"cells_if_missing_no_leaf":low*population}


def survey(conn,survey_code):
    plan=conn.execute("SELECT * FROM dry_surveys WHERE survey_code=%s",(survey_code,)).fetchone()
    if not plan:
        raise DomainError(404,"Shift survey not found")
    cells=conn.execute(
        "SELECT * FROM dry_survey_cells WHERE survey_code=%s "
        "ORDER BY draw_order NULLS LAST,cell_code",(survey_code,)).fetchall()
    photos={row["cell_code"]:row for row in conn.execute(
        "SELECT * FROM dry_survey_photos WHERE survey_code=%s",(survey_code,)).fetchall()}
    listed=[{**entry,"photo":photos.get(entry["cell_code"])} for entry in cells]
    draw=[entry["cell_code"] for entry in listed if entry["selected"]]
    return {**plan,"cells":listed,"draw":draw,
            "missing":[entry["cell_code"] for entry in listed
                       if entry["selected"] and entry["cell_code"] not in photos]}


def choose(pool,seed):
    """Four distinct cells: warm up every hard call, still leave confident ones a chance."""
    picks=min(SLOTS,len(pool))
    probs=allocate([row["difficulty"]+CONFIDENT_FLOOR for row in pool],picks)
    chosen=pool if picks==len(pool) else draw(pool,probs,seed)
    if len(chosen)!=picks:
        raise DomainError(422,"Survey draw could not fill its slots")
    return probs,chosen


def shadow_cells(conn,circuit_code):
    """Snapshot one hardest open shadow call per cell — one vote per physical cell."""
    groups={}
    for row in conn.execute(
            "SELECT a.code,a.cell_code,d.probabilities FROM grid_alerts AS a "
            "JOIN spectral_diagnoses AS d ON d.alert_code=a.code "
            "WHERE a.circuit_code=%s AND d.label='shadow' AND NOT EXISTS("
            "SELECT 1 FROM grid_closures AS c WHERE c.alert_code=a.code) "
            "ORDER BY a.code",
            (circuit_code,)).fetchall():
        entry={"alert_code":row["code"],"cell_code":row["cell_code"],
               "difficulty":difficulty(row["probabilities"])}
        held=groups.get(row["cell_code"])
        if held is None or (entry["difficulty"],entry["alert_code"])>(held["difficulty"],held["alert_code"]):
            groups[row["cell_code"]]=entry
    return [groups[cell_code] for cell_code in sorted(groups)]


def open_survey(conn,circuit_code,form,actor):
    circuit(conn,circuit_code)
    survey_code=f"{circuit_code}-{form.period_code}"
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)",(survey_code,))
    held=conn.execute("SELECT 1 FROM dry_surveys WHERE survey_code=%s",(survey_code,)).fetchone()
    if held:
        return survey(conn,survey_code)
    pool=shadow_cells(conn,circuit_code)
    if not pool:
        raise DomainError(409,"No open shadow call can enter a shift survey")
    probs,chosen=choose(pool,default_seed(survey_code))
    order={row["alert_code"]:index for index,row in enumerate(chosen,1)}
    conn.execute("INSERT INTO dry_surveys(survey_code,circuit_code,period_code,seed,population_size,"
                 "opened_by) VALUES (%s,%s,%s,%s,%s,%s)",
                 (survey_code,circuit_code,form.period_code,default_seed(survey_code),
                  len(pool),actor))
    for row,prob in zip(pool,probs,strict=True):
        conn.execute("INSERT INTO dry_survey_cells VALUES (%s,%s,%s,%s,%s,%s,%s)",
                     (survey_code,row["cell_code"],row["alert_code"],row["difficulty"],prob,
                      row["alert_code"] in order,order.get(row["alert_code"])))
    return survey(conn,survey_code)


def record_photo(conn,survey_code,form,actor):
    plan=conn.execute("SELECT * FROM dry_surveys WHERE survey_code=%s",(survey_code,)).fetchone()
    if not plan:
        raise DomainError(404,"Shift survey not found")
    entry=conn.execute("SELECT * FROM dry_survey_cells WHERE survey_code=%s AND cell_code=%s "
                       "AND selected",(survey_code,form.cell_code)).fetchone()
    if not entry:
        raise DomainError(404,"This cell is not on the shift survey list")
    target=cell(conn,plan["circuit_code"],form.cell_code)
    if form.physical_marker!=target["marker"]:
        raise DomainError(409,"A survey photograph must come from its original physical cell")
    alert_code=entry["alert_code"]
    late=bool(conn.execute("SELECT 1 FROM grid_closures WHERE alert_code=%s",
                           (alert_code,)).fetchone())
    base=alert(conn,alert_code)
    if base["circuit_code"]!=plan["circuit_code"] or base["cell_code"]!=form.cell_code:
        raise DomainError(409,"The surveyed alert belongs to a different physical cell")
    if not late:
        current(conn,alert_code)
        if conn.execute("SELECT 1 FROM local_recoveries WHERE alert_code=%s",
                        (alert_code,)).fetchone():
            raise DomainError(409,"Photograph the surveyed cell before local recovery")
    if not form.water_absent:
        raise DomainError(409,"A survey photograph needs the stop-water cell in view")
    row=conn.execute(
        "INSERT INTO dry_survey_photos(survey_code,cell_code,alert_code,physical_marker,no_flow_ref,"
        "photograph_ref,water_absent,leaves_visible,late,recorded_by) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (survey_code,form.cell_code,alert_code,form.physical_marker,form.no_flow_ref,
         form.photograph_ref,form.water_absent,form.leaves_visible,late,actor)).fetchone()
    if not survey(conn,survey_code)["missing"]:
        conn.execute("UPDATE dry_surveys SET status='settled',settled_at=now() "
                     "WHERE survey_code=%s AND status='provisional'",(survey_code,))
    return row


def estimate(conn,survey_code):
    plan=conn.execute("SELECT * FROM dry_surveys WHERE survey_code=%s",(survey_code,)).fetchone()
    if not plan:
        raise DomainError(404,"Shift survey not found")
    photos={row["cell_code"]:row["leaves_visible"] for row in conn.execute(
        "SELECT cell_code,leaves_visible FROM dry_survey_photos WHERE survey_code=%s",
        (survey_code,)).fetchall()}
    samples=[{"inclusion_prob":row["inclusion_prob"],
              "leaves_visible":photos.get(row["cell_code"])}
             for row in conn.execute(
                 "SELECT cell_code,inclusion_prob FROM dry_survey_cells "
                 "WHERE survey_code=%s AND selected ORDER BY draw_order",(survey_code,)).fetchall()]
    return {**summarize(samples,plan["population_size"]),
            "survey_code":survey_code,"period_code":plan["period_code"]}
