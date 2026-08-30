from flask import Flask, render_template, jsonify, request, send_from_directory
from werkzeug.utils import secure_filename
import requests, sqlite3, os, math, random
from datetime import datetime, timezone

from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "bhusentinel.db")
UPLOAD_DIR = os.path.join(BASE, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# NER monitoring sites. susceptibility is a prototype prior derived from location vulnerability;
# it must be replaced/validated with DEM/GSI/official susceptibility layers for production.
PLACES = [
    ("Gangtok","Sikkim",27.3389,88.6065,90,2100),
    ("Darjeeling","West Bengal",27.0360,88.2627,80,2050),
    ("Itanagar","Arunachal Pradesh",27.0844,93.6053,86,330),
    ("Shillong","Meghalaya",25.5788,91.8933,76,1496),
    ("Aizawl","Mizoram",23.7271,92.7176,84,1132),
    ("Kohima","Nagaland",25.6751,94.1086,81,1444),
    ("Imphal","Manipur",24.8170,93.9368,74,786),
    ("Agartala","Tripura",23.8315,91.2868,58,12),
    ("Tawang","Arunachal Pradesh",27.5860,91.8590,92,2669),
    ("Dibang Valley","Arunachal Pradesh",28.5000,95.7500,94,1200),
]

# Demo historical inventory used for map replay. These are example event records, not a
# complete official inventory. The UI labels them as historical/reference records.
HISTORICAL = [
    {"name":"Sikkim 2023 rainfall-triggered landslide zone","lat":27.3389,"lon":88.6065,"year":2023,"severity":"High","source":"Reference event"},
    {"name":"Arunachal Pradesh slope-failure reference zone","lat":27.5860,"lon":91.8590,"year":2022,"severity":"High","source":"Reference event"},
    {"name":"Dibang Valley landslide reference zone","lat":28.5000,"lon":95.7500,"year":2024,"severity":"High","source":"Reference event"},
    {"name":"Mizoram landslide reference zone","lat":23.7271,"lon":92.7176,"year":2023,"severity":"Moderate","source":"Reference event"},
]

def init_db():
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS reports(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reporter TEXT, location TEXT, lat REAL, lon REAL,
        report_type TEXT, description TEXT, photo TEXT,
        language TEXT, created_at TEXT, status TEXT DEFAULT 'PENDING'
    )""")
    con.execute("""CREATE TABLE IF NOT EXISTS alerts(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        location TEXT, level TEXT, risk REAL, message TEXT,
        created_at TEXT, channel TEXT, status TEXT
    )""")
    con.commit()
    con.close()

init_db()

def build_model():
    # Deterministic prototype training data. This is transparent and intentionally labeled
    # as synthetic until validated historical labels are supplied.
    rng = random.Random(26001)
    X, y = [], []
    for _ in range(5000):
        susceptibility = rng.uniform(20, 98)
        rain24 = rng.uniform(0, 300)
        forecast12 = rng.uniform(0, 220)
        soil = rng.uniform(0.05, 0.55)
        slope = rng.uniform(2, 55)
        ndvi = rng.uniform(0.1, 0.9)
        signal = (
            susceptibility * 0.52
            + min(23, rain24 * 0.075)
            + min(14, forecast12 * 0.055)
            + soil * 22
            + min(12, slope * 0.18)
            + max(0, 0.45 - ndvi) * 8
        )
        y.append(1 if signal >= 63 else 0)
        X.append([susceptibility, rain24, forecast12, soil, slope, ndvi])

    model = Pipeline([
        ("scale", StandardScaler()),
        ("rf", RandomForestClassifier(
            n_estimators=220, max_depth=10, random_state=26001,
            class_weight="balanced", n_jobs=-1
        ))
    ])
    model.fit(X, y)
    return model

MODEL = build_model()
FEATURES = ["susceptibility","rain_24h","forecast_12h","soil_moisture","slope","ndvi"]

def weather(lat, lon):
    r = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude":lat, "longitude":lon,
            "current":"temperature_2m,relative_humidity_2m,rain,wind_speed_10m",
            "hourly":"rain,soil_moisture_0_to_1cm,temperature_2m",
            "past_hours":24, "forecast_hours":12,
            "timezone":"auto"
        }, timeout=8
    )
    r.raise_for_status()
    return r.json()

def estimate_slope(place):
    # Prototype terrain prior. Real deployment should replace this with DEM-derived slope.
    susceptibility = place[4]
    return round(8 + susceptibility * 0.43, 1)

def estimate_ndvi(place):
    # Stable vegetation proxy for prototype demonstration; replace with Sentinel-2 derived NDVI.
    return round(max(0.12, min(0.82, 0.75 - (place[4]-50)/250)), 2)

def risk_for(place, rain_mult=1.0):
    name,state,lat,lon,sus,elev = place
    try:
        data = weather(lat, lon)
        cur = data["current"]
        h = data.get("hourly", {})
        rains = h.get("rain", [])
        soils = h.get("soil_moisture_0_to_1cm", [])
        rain24 = sum(rains[:24]) if rains else float(cur.get("rain",0) or 0)*24
        forecast = sum(rains[24:36]) if len(rains) >= 36 else 0
        soil = sum(soils[-6:])/len(soils[-6:]) if soils else 0.20
        rain24 *= rain_mult
        forecast *= rain_mult
        slope = estimate_slope(place)
        ndvi = estimate_ndvi(place)
        p = float(MODEL.predict_proba([[sus,rain24,forecast,soil,slope,ndvi]])[0][1])
        score = round(min(99.9, p*100), 1)
        level = "CRITICAL" if score >= 82 else "HIGH" if score >= 65 else "WATCH" if score >= 45 else "LOW"
        return {
            "name":name,"state":state,"lat":lat,"lon":lon,"elevation_m":elev,
            "risk":score,"level":level,"temperature":cur.get("temperature_2m"),
            "humidity":cur.get("relative_humidity_2m"),
            "rain24h":round(rain24,1),"forecast12h":round(forecast,1),
            "soil_moisture":round(soil,3),"wind":cur.get("wind_speed_10m"),
            "slope_deg":slope,"ndvi":ndvi,"ml_probability":score,
            "weather_source":"Open-Meteo","live":True
        }
    except Exception as e:
        return {
            "name":name,"state":state,"lat":lat,"lon":lon,"elevation_m":elev,
            "risk":None,"level":"OFFLINE","temperature":None,"humidity":None,
            "rain24h":None,"forecast12h":None,"soil_moisture":None,"wind":None,
            "slope_deg":estimate_slope(place),"ndvi":estimate_ndvi(place),
            "ml_probability":None,"weather_source":"Unavailable","live":False,
            "error":str(e)[:120]
        }

def all_risks():
    return [risk_for(p) for p in PLACES]

@app.route("/")
def home(): return render_template("index.html", page="home")

@app.route("/<page>")
def page(page):
    valid={"map","explore","ai","iot","command","intelligence","field","offline"}
    return render_template("index.html", page=page if page in valid else "home")

@app.route("/api/live")
def api_live():
    places = all_risks()
    return jsonify(
        updated=datetime.now(timezone.utc).isoformat(),
        region="North Eastern Region, India",
        model={"algorithm":"Random Forest","status":"trained","training_samples":5000,
               "features":FEATURES,
               "training_note":"Synthetic prototype scenarios; validate against official historical labels before operational use."},
        sources={"weather":"Open-Meteo","historical":"ISRO Landslide Atlas / official inventories should be connected for validated deployment",
                 "satellite":"Sentinel-2 / ISRO imagery layer","terrain":"DEM-derived slope planned/replace prototype prior"},
        places=places
    )

@app.route("/api/ai")
def api_ai():
    idx=max(0,min(len(PLACES)-1,int(request.args.get("id",0) or 0)))
    base=risk_for(PLACES[idx])
    if not base["live"]: return jsonify(error="Live data unavailable",location=base),503
    scenarios=[]
    for label,m in [("Current",1),("+25% rainfall",1.25),("+50% rainfall",1.5),("+100% rainfall",2)]:
        x=risk_for(PLACES[idx],m)
        scenarios.append({"name":label,"risk":x["risk"],"level":x["level"],"ml_probability":x["ml_probability"],
                          "rain24h":x["rain24h"],"forecast12h":x["forecast12h"]})
    return jsonify(location=base,scenarios=scenarios,model="Random Forest prototype",features=FEATURES)

@app.route("/api/model")
def api_model():
    rf=MODEL.named_steps["rf"]
    return jsonify(status="trained",algorithm="Random Forest Classifier",
                   estimators=rf.n_estimators,training_samples=5000,features=FEATURES,
                   validation_note="Prototype synthetic labels; do not claim operational accuracy.")

@app.route("/api/history")
def api_history():
    return jsonify(records=HISTORICAL, note="Reference/demo inventory. Connect validated official landslide records for production.")

@app.route("/api/reports", methods=["GET","POST"])
def reports():
    if request.method=="GET":
        con=sqlite3.connect(DB); con.row_factory=sqlite3.Row
        rows=[dict(x) for x in con.execute("SELECT * FROM reports ORDER BY id DESC LIMIT 50")]
        con.close(); return jsonify(reports=rows)
    f=request.files.get("photo")
    photo=None
    if f and f.filename:
        safe=secure_filename(f.filename)
        stamp=datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        photo=f"{stamp}_{safe}"
        f.save(os.path.join(UPLOAD_DIR,photo))
    data=request.form
    try: lat=float(data.get("lat","0")); lon=float(data.get("lon","0"))
    except: lat=lon=0
    con=sqlite3.connect(DB)
    con.execute("""INSERT INTO reports(reporter,location,lat,lon,report_type,description,photo,language,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (data.get("reporter","Anonymous"),data.get("location","Unknown"),lat,lon,
                 data.get("report_type","Crack/slope movement"),data.get("description",""),
                 photo,data.get("language","English"),datetime.now(timezone.utc).isoformat()))
    con.commit(); con.close()
    return jsonify(ok=True,message="Geo-tagged field report received for human verification.",photo=photo)

@app.route("/uploads/<path:name>")
def uploads(name): return send_from_directory(UPLOAD_DIR,name)

@app.route("/api/alerts", methods=["GET","POST"])
def alerts():
    if request.method=="GET":
        con=sqlite3.connect(DB); con.row_factory=sqlite3.Row
        rows=[dict(x) for x in con.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT 30")]
        con.close(); return jsonify(alerts=rows)
    d=request.get_json(silent=True) or {}
    location=d.get("location","Unknown"); risk=float(d.get("risk",0)); level=d.get("level","HIGH")
    message=d.get("message",f"{level} landslide risk at {location}. Verify locally and follow district guidance.")
    # Optional Twilio integration. If credentials are absent, retain an auditable demo alert.
    channel="APP/SIMULATION"
    status="QUEUED"
    try:
        from twilio.rest import Client
        sid=os.getenv("TWILIO_ACCOUNT_SID"); token=os.getenv("TWILIO_AUTH_TOKEN")
        to=os.getenv("ALERT_TO"); frm=os.getenv("TWILIO_FROM")
        if sid and token and to and frm:
            Client(sid,token).messages.create(body=message,from_=frm,to=to)
            channel="SMS/TWILIO"; status="SENT"
    except Exception:
        pass
    con=sqlite3.connect(DB)
    con.execute("INSERT INTO alerts(location,level,risk,message,created_at,channel,status) VALUES(?,?,?,?,?,?,?)",
                (location,level,risk,message,datetime.now(timezone.utc).isoformat(),channel,status))
    con.commit(); con.close()
    return jsonify(ok=True,channel=channel,status=status,message=message)

@app.route("/health")
def health(): return jsonify(status="ok",service="BHUSENTINEL NEXUS AI",model="trained")

if __name__=="__main__":
    app.run(host="0.0.0.0",port=int(os.getenv("PORT","5000")))
