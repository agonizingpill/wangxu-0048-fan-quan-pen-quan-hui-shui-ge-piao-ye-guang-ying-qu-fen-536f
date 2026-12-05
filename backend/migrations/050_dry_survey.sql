CREATE TABLE dry_surveys(
    survey_code text PRIMARY KEY,
    circuit_code text NOT NULL REFERENCES fountain_circuits(code),
    period_code text NOT NULL,
    seed text NOT NULL,
    population_size integer NOT NULL CHECK(population_size > 0),
    status text NOT NULL DEFAULT 'provisional' CHECK(status IN ('provisional','settled')),
    opened_by text NOT NULL REFERENCES users(username),
    opened_at timestamptz NOT NULL DEFAULT now(),
    settled_at timestamptz,
    UNIQUE(circuit_code,period_code)
);

CREATE TABLE dry_survey_cells(
    survey_code text NOT NULL REFERENCES dry_surveys(survey_code),
    cell_code text NOT NULL,
    alert_code text NOT NULL REFERENCES grid_alerts(code),
    difficulty double precision NOT NULL CHECK(difficulty BETWEEN 0 AND 0.5),
    inclusion_prob double precision NOT NULL CHECK(inclusion_prob > 0 AND inclusion_prob <= 1),
    selected boolean NOT NULL,
    draw_order integer CHECK(draw_order BETWEEN 1 AND 4),
    PRIMARY KEY(survey_code,cell_code),
    UNIQUE(survey_code,alert_code),
    UNIQUE(survey_code,draw_order),
    CHECK(selected = (draw_order IS NOT NULL))
);

CREATE TABLE dry_survey_photos(
    survey_code text NOT NULL,
    cell_code text NOT NULL,
    alert_code text NOT NULL REFERENCES grid_alerts(code),
    physical_marker text NOT NULL,
    no_flow_ref text NOT NULL UNIQUE,
    photograph_ref text NOT NULL UNIQUE,
    water_absent boolean NOT NULL,
    leaves_visible boolean NOT NULL,
    late boolean NOT NULL DEFAULT false,
    recorded_by text NOT NULL REFERENCES users(username),
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(survey_code,cell_code),
    FOREIGN KEY(survey_code,cell_code) REFERENCES dry_survey_cells(survey_code,cell_code),
    CHECK(water_absent)
);
