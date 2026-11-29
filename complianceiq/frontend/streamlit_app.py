import html
import os

import requests
import streamlit as st
import streamlit.components.v1 as components

try:
    import plotly.graph_objects as go

    PLOTLY_AVAILABLE = True
except ImportError:
    PLOTLY_AVAILABLE = False


st.set_page_config(
    page_title="ComplianceIQ // Command Center",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _get_api_url() -> str:
    # Priority: Streamlit secrets (Streamlit Cloud) > env var > local default
    try:
        if "API_URL" in st.secrets:
            return str(st.secrets["API_URL"]).rstrip("/")
    except Exception:
        pass
    return os.getenv("API_URL", "http://127.0.0.1:8080/api").rstrip("/")


API_URL = _get_api_url()
API_ROOT = API_URL[:-4] if API_URL.endswith("/api") else API_URL

DEPARTMENTS = ["hr", "legal", "data_privacy"]
DEPARTMENT_LABELS = {
    "hr": "Human Resources",
    "legal": "Legal",
    "data_privacy": "Data Privacy",
}
DEPARTMENT_MAP = {}

RISK_CONFIG = {
    "LOW": {"color": "#44d62c", "bg": "rgba(68, 214, 44, 0.14)", "border": "rgba(68, 214, 44, 0.45)", "label": "LOW RISK"},
    "MEDIUM": {"color": "#f59e0b", "bg": "rgba(245, 158, 11, 0.14)", "border": "rgba(245, 158, 11, 0.45)", "label": "MEDIUM RISK"},
    "HIGH": {"color": "#ef4444", "bg": "rgba(239, 68, 68, 0.14)", "border": "rgba(239, 68, 68, 0.45)", "label": "HIGH RISK"},
    "CRITICAL": {"color": "#a855f7", "bg": "rgba(168, 85, 247, 0.16)", "border": "rgba(168, 85, 247, 0.5)", "label": "CRITICAL RISK"},
}

NAV_ITEMS = [
    ("analysis", "Document Analysis"),
    ("qa", "Compliance Q&A"),
    ("gap", "Gap Analysis"),
    ("audit", "Audit Trail"),
]


def _inject_styles() -> None:
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Rajdhani:wght@600;700&display=swap');

        :root {
            --rz-bg: #060709;
            --rz-surface: #0d0f14;
            --rz-surface-2: #13161d;
            --rz-border: rgba(255, 255, 255, 0.09);
            --rz-green: #44d62c;
            --rz-green-glow: rgba(68, 214, 44, 0.35);
            --rz-text: #f4f4f5;
            --rz-muted: #9ca3af;
        }

        /* Global Obsidian Dark Canvas */
        [data-testid="stAppViewContainer"] {
            background:
                radial-gradient(900px 420px at 50% -80px, rgba(68, 214, 44, 0.12), transparent 65%),
                radial-gradient(700px 380px at 85% 15%, rgba(16, 185, 129, 0.07), transparent 60%),
                var(--rz-bg);
            color: var(--rz-text);
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        }

        [data-testid="stHeader"] {
            background: transparent;
            height: 2.8rem;
        }

        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #090b0f 0%, #050608 100%);
            border-right: 1px solid rgba(68, 214, 44, 0.16);
        }

        [data-testid="stSidebar"] > div:first-child {
            padding-top: 1.25rem;
        }

        [data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
            gap: 0.65rem;
        }

        .block-container {
            padding-top: 3.6rem !important;
            padding-bottom: 2.5rem;
            max-width: 1220px;
        }

        [data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] {
            gap: 0.65rem;
        }

        h1, h2, h3, .rz-heading {
            font-family: 'Rajdhani', 'Inter', sans-serif;
            letter-spacing: 0.04em;
            color: #ffffff;
            margin-top: 0.1rem;
            margin-bottom: 0.1rem;
        }

        /* Radio accent matching Razer green even without config.toml */
        [data-baseweb="radio"] input:checked + div {
            border-color: var(--rz-green) !important;
        }
        [data-baseweb="radio"] input:checked + div > div {
            background-color: var(--rz-green) !important;
        }

        /* Clean tight iframe wrapper for 3D hero */
        iframe[title="streamlit_app._render_3d_hero"],
        [data-testid="stIFrame"] {
            display: block;
            margin: 0 !important;
        }

        /* Futuristic Hardware Buttons */
        .stButton > button, .stDownloadButton > button {
            border-radius: 10px;
            font-weight: 600;
            letter-spacing: 0.02em;
            transition: transform 0.22s cubic-bezier(0.22, 1, 0.36, 1),
                        box-shadow 0.22s ease,
                        border-color 0.22s ease,
                        background 0.22s ease;
        }
        .stButton > button[kind="primary"] {
            background: linear-gradient(135deg, #44d62c 0%, #22c55e 100%);
            color: #050505;
            border: 1px solid #65f04e;
            box-shadow: 0 4px 18px rgba(68, 214, 44, 0.28);
        }
        .stButton > button[kind="primary"]:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 26px rgba(68, 214, 44, 0.48);
            border-color: #96ff85;
        }
        .stButton > button[kind="secondary"], .stDownloadButton > button {
            background: linear-gradient(145deg, #151821 0%, #0d0f15 100%);
            color: #e4e4e7;
            border: 1px solid rgba(255, 255, 255, 0.12);
            box-shadow: 0 6px 16px rgba(0, 0, 0, 0.45);
        }
        .stButton > button[kind="secondary"]:hover, .stDownloadButton > button:hover {
            transform: translateY(-2px);
            border-color: rgba(68, 214, 44, 0.65);
            color: #ffffff;
            box-shadow: 0 8px 22px rgba(0, 0, 0, 0.65), 0 0 16px rgba(68, 214, 44, 0.18);
        }

        /* Inputs, Selectboxes, Expanders, Chat */
        [data-baseweb="select"] > div,
        [data-baseweb="input"] > div,
        .stTextInput > div > div {
            background-color: #0f1218 !important;
            border-color: rgba(255, 255, 255, 0.12) !important;
            color: #f4f4f5 !important;
            border-radius: 10px !important;
        }
        [data-baseweb="select"] > div:focus-within,
        .stTextInput > div > div:focus-within {
            border-color: var(--rz-green) !important;
            box-shadow: 0 0 0 1px rgba(68, 214, 44, 0.35) !important;
        }

        [data-testid="stFileUploader"] section {
            background: linear-gradient(145deg, #10131a, #0a0c10);
            border: 1px dashed rgba(68, 214, 44, 0.38);
            border-radius: 12px;
        }

        [data-testid="stExpander"] {
            background: linear-gradient(145deg, #11141c 0%, #0b0d12 100%);
            border: 1px solid rgba(255, 255, 255, 0.09);
            border-radius: 12px;
        }

        [data-testid="stChatMessage"] {
            background: linear-gradient(145deg, rgba(18, 21, 29, 0.92), rgba(10, 12, 17, 0.95));
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 14px;
            padding: 0.9rem 1.1rem;
            box-shadow: 0 10px 26px rgba(0, 0, 0, 0.45);
        }

        /* Realistic 3D Perspective Cards */
        .rz-3d-grid {
            perspective: 1100px;
        }
        .rz-card-3d {
            background: linear-gradient(155deg, rgba(24, 28, 38, 0.94) 0%, rgba(11, 13, 18, 0.98) 100%);
            border: 1px solid rgba(255, 255, 255, 0.09);
            border-top: 1px solid rgba(255, 255, 255, 0.18);
            border-radius: 14px;
            padding: 1.05rem 1.2rem;
            margin-bottom: 0.85rem;
            box-shadow:
                0 16px 34px rgba(0, 0, 0, 0.6),
                inset 0 1px 0 rgba(255, 255, 255, 0.08);
            transform: perspective(900px) rotateX(0deg) rotateY(0deg) translateZ(0);
            transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1),
                        border-color 0.28s ease,
                        box-shadow 0.28s ease;
            position: relative;
            overflow: hidden;
        }
        .rz-card-3d::before {
            content: "";
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 2px;
            background: linear-gradient(90deg, transparent, rgba(68, 214, 44, 0.7), transparent);
            opacity: 0.45;
            transition: opacity 0.28s ease;
        }
        .rz-card-3d:hover {
            transform: perspective(900px) rotateX(2.5deg) translateY(-4px);
            border-color: rgba(68, 214, 44, 0.42);
            box-shadow:
                0 22px 44px rgba(0, 0, 0, 0.78),
                0 0 24px rgba(68, 214, 44, 0.14),
                inset 0 1px 0 rgba(255, 255, 255, 0.14);
        }
        .rz-card-3d:hover::before {
            opacity: 1;
        }

        .rz-metric-label {
            font-size: 0.72rem;
            text-transform: uppercase;
            letter-spacing: 0.1em;
            color: #9ca3af;
            font-weight: 600;
            margin-bottom: 0.35rem;
        }
        .rz-metric-value {
            font-family: 'Rajdhani', 'Inter', sans-serif;
            font-size: 1.55rem;
            font-weight: 700;
            color: #ffffff;
            line-height: 1.15;
            word-break: break-word;
        }

        .rz-section-title {
            font-family: 'Rajdhani', 'Inter', sans-serif;
            font-size: 1.05rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: #e4e4e7;
            border-left: 3px solid var(--rz-green);
            padding-left: 0.65rem;
            margin: 1.1rem 0 0.75rem 0;
        }

        /* Semantic Pills, Risk Clauses, Recommendations */
        .rz-risk-badge {
            display: inline-block;
            padding: 0.3rem 0.8rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 700;
            letter-spacing: 0.06em;
        }
        .rz-clause-card {
            background: linear-gradient(155deg, rgba(38, 17, 22, 0.92), rgba(16, 10, 14, 0.96));
            border: 1px solid rgba(239, 68, 68, 0.28);
            border-left: 4px solid #ef4444;
            border-radius: 12px;
            padding: 0.9rem 1.05rem;
            margin-bottom: 0.65rem;
            box-shadow: 0 10px 24px rgba(0, 0, 0, 0.45);
            transition: transform 0.2s ease, border-color 0.2s ease;
        }
        .rz-clause-card:hover {
            transform: translateX(3px);
            border-color: rgba(239, 68, 68, 0.6);
        }
        .rz-clause-title {
            font-weight: 600;
            color: #fca5a5;
            margin-bottom: 0.28rem;
            font-size: 0.95rem;
        }
        .rz-clause-desc {
            color: #d1d5db;
            font-size: 0.88rem;
            line-height: 1.48;
        }
        .rz-rec-card {
            background: linear-gradient(155deg, rgba(16, 32, 20, 0.88), rgba(10, 14, 12, 0.96));
            border: 1px solid rgba(68, 214, 44, 0.25);
            border-left: 4px solid var(--rz-green);
            border-radius: 12px;
            padding: 0.8rem 1rem;
            margin-bottom: 0.6rem;
            color: #e5e7eb;
            font-size: 0.9rem;
            line-height: 1.45;
            box-shadow: 0 10px 24px rgba(0, 0, 0, 0.4);
        }
        .rz-tag {
            display: inline-block;
            background: rgba(68, 214, 44, 0.1);
            color: #86efac;
            border: 1px solid rgba(68, 214, 44, 0.32);
            padding: 0.28rem 0.72rem;
            border-radius: 999px;
            margin: 0.22rem 0.28rem 0.22rem 0;
            font-size: 0.8rem;
            font-weight: 500;
        }
        .rz-source-chip {
            display: inline-block;
            background: rgba(255, 255, 255, 0.05);
            color: #d4d4d8;
            border: 1px solid rgba(255, 255, 255, 0.14);
            padding: 0.25rem 0.7rem;
            border-radius: 8px;
            margin: 0.18rem 0.3rem 0.18rem 0;
            font-size: 0.78rem;
        }
        .rz-faith-ok {
            display: inline-block;
            background: rgba(68, 214, 44, 0.14);
            color: #65f04e;
            border: 1px solid rgba(68, 214, 44, 0.45);
            padding: 0.2rem 0.65rem;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 600;
            margin-bottom: 0.45rem;
        }
        .rz-faith-warn {
            display: inline-block;
            background: rgba(245, 158, 11, 0.15);
            color: #fcd34d;
            border: 1px solid rgba(245, 158, 11, 0.45);
            padding: 0.2rem 0.65rem;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 600;
            margin-bottom: 0.45rem;
        }
        .rz-doc-pill {
            display: flex;
            justify-content: space-between;
            align-items: center;
            background: linear-gradient(145deg, #12151d, #0a0c10);
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-left: 3px solid var(--rz-green);
            border-radius: 9px;
            padding: 0.5rem 0.7rem;
            margin-bottom: 0.45rem;
            font-size: 0.82rem;
            color: #f4f4f5;
        }
        [data-testid="stCaptionContainer"] {
            margin-top: -0.25rem;
            margin-bottom: 0.2rem;
        }

        .rz-nav-divider {
            height: 1px;
            background: linear-gradient(90deg, rgba(68, 214, 44, 0.45), rgba(255, 255, 255, 0.08), transparent);
            margin: -0.25rem 0 -0.15rem 0;
        }
        .rz-sidebar-rule {
            height: 1px;
            background: rgba(255, 255, 255, 0.09);
            margin: 0.45rem 0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_3d_hero(backend_ok: bool) -> None:
    dept_label = html.escape(DEPARTMENT_LABELS.get(st.session_state.department, st.session_state.department).upper())
    doc_count = len(st.session_state.uploaded_docs)
    status_label = "API ONLINE" if backend_ok else "API STANDBY"
    status_color = "#44d62c" if backend_ok else "#f59e0b"

    hero_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8" />
      <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Rajdhani:wght@600;700&display=swap');
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
          background: transparent;
          font-family: 'Inter', sans-serif;
          overflow: hidden;
        }}
        .hero-shell {{
          position: relative;
          width: 100%;
          height: 178px;
          border-radius: 14px;
          overflow: hidden;
          background:
            radial-gradient(560px 240px at 80% 50%, rgba(68, 214, 44, 0.16), transparent 70%),
            linear-gradient(135deg, #07080b 0%, #0e1118 55%, #07090d 100%);
          border: 1px solid rgba(68, 214, 44, 0.28);
          box-shadow: 0 14px 34px rgba(0, 0, 0, 0.68), inset 0 1px 0 rgba(255, 255, 255, 0.1);
          display: flex;
          align-items: center;
          justify-content: space-between;
          padding: 0 26px;
        }}
        .hero-shell::after {{
          content: "";
          position: absolute;
          inset: 0;
          background: linear-gradient(90deg, rgba(7,8,11,0.95) 0%, rgba(7,8,11,0.72) 52%, rgba(7,8,11,0.06) 100%);
          pointer-events: none;
          z-index: 1;
        }}
        #canvas-3d {{
          position: absolute;
          inset: 0;
          width: 100%;
          height: 100%;
          z-index: 0;
        }}
        .hud-left {{
          position: relative;
          z-index: 2;
          max-width: 58%;
        }}
        .eyebrow {{
          display: inline-flex;
          align-items: center;
          gap: 8px;
          font-size: 11px;
          font-weight: 600;
          letter-spacing: 0.15em;
          text-transform: uppercase;
          color: #44d62c;
          margin-bottom: 6px;
        }}
        .dot {{
          width: 7px;
          height: 7px;
          border-radius: 50%;
          background: {status_color};
          box-shadow: 0 0 10px {status_color};
        }}
        .title {{
          font-family: 'Rajdhani', sans-serif;
          font-size: 34px;
          font-weight: 700;
          letter-spacing: 0.04em;
          color: #ffffff;
          line-height: 1.05;
        }}
        .title span {{
          color: #44d62c;
          text-shadow: 0 0 18px rgba(68, 214, 44, 0.45);
        }}
        .subtitle {{
          margin-top: 6px;
          font-size: 13px;
          color: #b4bcc8;
          line-height: 1.4;
        }}
        .hud-pills {{
          margin-top: 12px;
          display: flex;
          gap: 8px;
          flex-wrap: nowrap;
        }}
        .pill {{
          background: rgba(13, 16, 23, 0.78);
          border: 1px solid rgba(255, 255, 255, 0.14);
          backdrop-filter: blur(8px);
          color: #e4e4e7;
          padding: 5px 12px;
          border-radius: 999px;
          font-size: 11.5px;
          font-weight: 600;
          letter-spacing: 0.06em;
        }}
        .pill-accent {{
          border-color: rgba(68, 214, 44, 0.45);
          color: #86efac;
        }}
      </style>
    </head>
    <body>
      <div class="hero-shell" id="heroShell">
        <canvas id="canvas-3d"></canvas>
        <div class="hud-left">
          <div class="eyebrow">
            <span class="dot"></span>
            <span>{status_label} // NEURAL COMPLIANCE ENGINE</span>
          </div>
          <div class="title">COMPLIANCE<span>IQ</span></div>
          <div class="subtitle">
            Real-time regulatory intelligence, clause risk telemetry, and policy gap verification.
          </div>
          <div class="hud-pills">
            <span class="pill pill-accent">DEPT: {dept_label}</span>
            <span class="pill">VAULT: {doc_count} DOCS</span>
          </div>
        </div>
      </div>

      <script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
      <script>
        (function() {{
          const canvas = document.getElementById('canvas-3d');
          const shell = document.getElementById('heroShell');
          let mouseX = 0, mouseY = 0;

          shell.addEventListener('mousemove', (e) => {{
            const rect = shell.getBoundingClientRect();
            mouseX = ((e.clientX - rect.left) / rect.width) * 2 - 1;
            mouseY = ((e.clientY - rect.top) / rect.height) * 2 - 1;
          }});
          shell.addEventListener('mouseleave', () => {{
            mouseX = 0;
            mouseY = 0;
          }});

          if (typeof THREE !== 'undefined') {{
            const renderer = new THREE.WebGLRenderer({{ canvas, alpha: true, antialias: true }});
            renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

            const scene = new THREE.Scene();
            const camera = new THREE.PerspectiveCamera(42, shell.clientWidth / shell.clientHeight, 0.1, 100);
            camera.position.set(0, 0, 5.2);

            const group = new THREE.Group();
            group.position.set(2.3, 0, 0);
            scene.add(group);

            // Obsidian metallic core
            const coreGeo = new THREE.IcosahedronGeometry(1.05, 1);
            const coreMat = new THREE.MeshStandardMaterial({{
              color: 0x0e1318,
              metalness: 0.88,
              roughness: 0.22,
              flatShading: true
            }});
            const coreMesh = new THREE.Mesh(coreGeo, coreMat);
            group.add(coreMesh);

            // Razer neon wireframe cage
            const wireGeo = new THREE.IcosahedronGeometry(1.16, 1);
            const wireMat = new THREE.MeshBasicMaterial({{
              color: 0x44d62c,
              wireframe: true,
              transparent: true,
              opacity: 0.58
            }});
            const wireMesh = new THREE.Mesh(wireGeo, wireMat);
            group.add(wireMesh);

            // Gyroscopic rings
            const ring1 = new THREE.Mesh(
              new THREE.TorusGeometry(1.58, 0.022, 16, 100),
              new THREE.MeshBasicMaterial({{ color: 0x44d62c, transparent: true, opacity: 0.72 }})
            );
            ring1.rotation.x = Math.PI / 3;
            group.add(ring1);

            const ring2 = new THREE.Mesh(
              new THREE.TorusGeometry(1.86, 0.014, 16, 100),
              new THREE.MeshBasicMaterial({{ color: 0x9ca3af, transparent: true, opacity: 0.35 }})
            );
            ring2.rotation.y = Math.PI / 3;
            group.add(ring2);

            // Particle field
            const pCount = 120;
            const pPos = new Float32Array(pCount * 3);
            for (let i = 0; i < pCount; i++) {{
              pPos[i * 3] = (Math.random() - 0.5) * 9;
              pPos[i * 3 + 1] = (Math.random() - 0.5) * 3.8;
              pPos[i * 3 + 2] = (Math.random() - 0.5) * 4;
            }}
            const pGeo = new THREE.BufferGeometry();
            pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
            const pMat = new THREE.PointsMaterial({{ color: 0x44d62c, size: 0.035, transparent: true, opacity: 0.6 }});
            const points = new THREE.Points(pGeo, pMat);
            scene.add(points);

            // Realistic studio lighting
            const ambient = new THREE.AmbientLight(0xffffff, 0.5);
            scene.add(ambient);

            const greenLight = new THREE.PointLight(0x44d62c, 3.2, 14);
            greenLight.position.set(3.5, 2.2, 3.5);
            scene.add(greenLight);

            const rimLight = new THREE.PointLight(0x38bdf8, 2.0, 12);
            rimLight.position.set(-2.5, -2.0, 2.5);
            scene.add(rimLight);

            function resize() {{
              const w = shell.clientWidth || 800;
              const h = shell.clientHeight || 178;
              renderer.setSize(w, h, false);
              camera.aspect = w / h;
              camera.updateProjectionMatrix();
              group.position.x = w < 640 ? 1.35 : 2.35;
            }}
            window.addEventListener('resize', resize);
            resize();

            function animate() {{
              requestAnimationFrame(animate);
              coreMesh.rotation.y += 0.0055;
              coreMesh.rotation.x += 0.0025;
              wireMesh.rotation.y -= 0.004;
              wireMesh.rotation.z += 0.003;
              ring1.rotation.z += 0.007;
              ring2.rotation.x -= 0.005;
              points.rotation.y += 0.0008;

              group.rotation.y += (mouseX * 0.45 - group.rotation.y) * 0.06;
              group.rotation.x += (mouseY * 0.35 - group.rotation.x) * 0.06;
              renderer.render(scene, camera);
            }}
            animate();
          }} else {{
            // Lightweight fallback if CDN is blocked offline
            const ctx = canvas.getContext('2d');
            let t = 0;
            function drawFallback() {{
              const w = canvas.width = shell.clientWidth;
              const h = canvas.height = shell.clientHeight;
              ctx.clearRect(0, 0, w, h);
              const cx = w * 0.78, cy = h * 0.5;
              for (let r = 42; r <= 90; r += 24) {{
                ctx.beginPath();
                ctx.ellipse(cx, cy, r, r * 0.45, t + r * 0.02, 0, Math.PI * 2);
                ctx.strokeStyle = 'rgba(68, 214, 44, 0.45)';
                ctx.lineWidth = 1.5;
                ctx.stroke();
              }}
              t += 0.015;
              requestAnimationFrame(drawFallback);
            }}
            drawFallback();
          }}
        }})();
      </script>
    </body>
    </html>
    """
    components.html(hero_html, height=180)


def _init_state(user_email: str | None) -> None:
    defaults = {
        "department": (
            DEPARTMENT_MAP[user_email.lower()]
            if user_email and user_email.lower() in DEPARTMENT_MAP
            else "hr"
        ),
        "uploaded_docs": [],
        "analysis_cache": {},
        "qa_session_id": None,
        "qa_messages": [],
        "gap_session_id": None,
        "gap_messages": [],
        "gap_sources": [],
        "gap_topic": "",
        "gap_topic_input": "",
        "gap_report_ready": False,
        "gap_export_cache": {},
        "gap_diff_text": None,
        "audit_entries": None,
        "audit_csv": None,
        "audit_error": None,
        "active_nav": "analysis",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


@st.cache_data(ttl=30, show_spinner=False)
def _check_backend_health(root_url: str) -> bool:
    try:
        resp = requests.get(f"{root_url}/", timeout=3)
        return resp.status_code == 200
    except requests.RequestException:
        return False


def _api_request(method: str, path: str, timeout: int = 90, **kwargs):
    url = f"{API_URL}{path}"
    try:
        resp = requests.request(method, url, timeout=timeout, **kwargs)
    except requests.Timeout:
        return None, "The request timed out. The backend may be waking up or processing a large document."
    except requests.ConnectionError:
        return None, f"Could not connect to the backend at `{API_URL}`. Start FastAPI (`uvicorn app.main:app --reload`)."
    except requests.RequestException as exc:
        return None, f"Network error: {exc}"

    if resp.status_code != 200:
        detail = ""
        try:
            payload = resp.json()
            if isinstance(payload, dict) and payload.get("detail"):
                detail = f" ({payload['detail']})"
        except Exception:
            pass
        return None, f"Backend returned status {resp.status_code}{detail}."

    return resp, None


def _handle_auth() -> tuple[bool, str | None]:
    try:
        auth_enabled = "auth" in st.secrets and hasattr(st, "user")
    except Exception:
        auth_enabled = False

    if not auth_enabled:
        return False, None

    if not st.user.is_logged_in:
        _, col_mid, _ = st.columns([1, 2, 1])
        with col_mid:
            st.markdown(
                """
                <div class="rz-card-3d" style="margin-top:2rem;text-align:center;">
                    <div class="rz-metric-label">WORKSPACE ACCESS</div>
                    <h2 style="margin:0.4rem 0;">COMPLIANCE<span style="color:#44d62c;">IQ</span></h2>
                    <p style="color:#9ca3af;font-size:0.9rem;">Sign in with your workspace account to access compliance telemetry.</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button("Sign in with Google", type="primary", use_container_width=True):
                st.login()
        st.stop()

    return True, st.user.email


def _render_sidebar(auth_enabled: bool, user_email: str | None) -> None:
    with st.sidebar:
        st.markdown("### CONTROL PANEL")
        if auth_enabled and user_email:
            st.success(f"Signed in: {user_email}")
            if st.button("Sign out", use_container_width=True):
                st.logout()

        st.selectbox(
            "Department Scope",
            DEPARTMENTS,
            key="department",
            format_func=lambda d: DEPARTMENT_LABELS.get(d, d),
            help="Controls which documents you see and can query (enforced server-side).",
        )

        st.markdown('<div class="rz-sidebar-rule"></div>', unsafe_allow_html=True)
        st.markdown("### INGEST DOCUMENT")

        doc_type = st.radio(
            "Document Type",
            ["regulation", "policy"],
            format_func=lambda t: "Regulation" if t == "regulation" else "Policy",
            horizontal=True,
        )
        uploaded_file = st.file_uploader(
            "Drop PDF, TXT, PNG, or JPG",
            type=["pdf", "txt", "png", "jpg"],
            help="Supports digital PDFs, text files, and scanned images (OCR).",
        )

        if st.button("Upload & Index", type="primary", use_container_width=True, disabled=uploaded_file is None):
            with st.spinner("Extracting, chunking & vector-indexing..."):
                resp, err = _api_request(
                    "POST",
                    "/upload",
                    timeout=120,
                    files={"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)},
                    data={"doc_type": doc_type, "department": st.session_state.department},
                )
            if err:
                st.error(err)
            else:
                data = resp.json()
                version = data.get("version", 1)
                is_new = data.get("is_new_content", True)
                status_note = f"v{version}" + (" • new" if is_new else " • unchanged")
                st.success(f"{data['chunks_stored']} chunks indexed (`{data['doc_name']}`, {status_note})")

                existing = [
                    d for d in st.session_state.uploaded_docs
                    if not (d["name"] == data["doc_name"] and d["type"] == doc_type)
                ]
                existing.append({
                    "name": data["doc_name"],
                    "type": doc_type,
                    "version": version,
                    "chunks": data["chunks_stored"],
                })
                st.session_state.uploaded_docs = existing

        if st.session_state.uploaded_docs:
            st.markdown('<div class="rz-sidebar-rule"></div>', unsafe_allow_html=True)
            st.markdown(f"**DOCUMENT VAULT ({len(st.session_state.uploaded_docs)})**")
            for doc in st.session_state.uploaded_docs:
                ver = f"v{doc.get('version', 1)}"
                safe_name = html.escape(doc["name"])
                safe_type = html.escape(doc["type"].upper())
                st.markdown(
                    f"""
                    <div class="rz-doc-pill">
                        <span><b>{safe_name}</b></span>
                        <span style="color:#86efac;font-size:0.75rem;">{safe_type} • {ver}</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )


def _render_risk_badge(risk_level: str) -> str:
    cfg = RISK_CONFIG.get(
        risk_level,
        {"color": "#e4e4e7", "bg": "rgba(255,255,255,0.08)", "border": "rgba(255,255,255,0.2)", "label": risk_level},
    )
    return (
        f'<span class="rz-risk-badge" style="color:{cfg["color"]};'
        f'background:{cfg["bg"]};border:1px solid {cfg["border"]};">'
        f'{html.escape(cfg["label"])}</span>'
    )


def _render_risk_gauge(score: int, risk_level: str) -> None:
    cfg = RISK_CONFIG.get(risk_level, {"color": "#44d62c"})
    if PLOTLY_AVAILABLE:
        fig = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=score,
                number={"suffix": " / 100", "font": {"size": 30, "color": "#ffffff", "family": "Rajdhani, sans-serif"}},
                title={"text": "RISK TELEMETRY INDEX", "font": {"size": 12, "color": "#9ca3af"}},
                gauge={
                    "axis": {"range": [0, 100], "tickcolor": "#6b7280", "tickfont": {"color": "#9ca3af", "size": 10}},
                    "bar": {"color": cfg["color"], "thickness": 0.3},
                    "bgcolor": "rgba(255,255,255,0.04)",
                    "borderwidth": 1,
                    "bordercolor": "rgba(255,255,255,0.12)",
                    "steps": [
                        {"range": [0, 35], "color": "rgba(68, 214, 44, 0.14)"},
                        {"range": [35, 65], "color": "rgba(245, 158, 11, 0.14)"},
                        {"range": [65, 85], "color": "rgba(239, 68, 68, 0.14)"},
                        {"range": [85, 100], "color": "rgba(168, 85, 247, 0.16)"},
                    ],
                },
            )
        )
        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=18, r=18, t=36, b=8),
            height=210,
        )
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    else:
        st.markdown(
            f"""
            <div class="rz-card-3d">
                <div class="rz-metric-label">RISK TELEMETRY INDEX</div>
                <div class="rz-metric-value" style="color:{cfg['color']};">{score} / 100</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.progress(score / 100)


def _render_analysis_view() -> None:
    st.markdown("### DOCUMENT RISK TELEMETRY")
    st.caption("Deep-scan any indexed regulation or policy for risk score, key clauses, and remediation actions.")

    if not st.session_state.uploaded_docs:
        st.markdown(
            """
            <div class="rz-card-3d">
                <div class="rz-metric-label">NO DOCUMENTS IN VAULT</div>
                <div style="color:#d1d5db;font-size:0.94rem;">
                    Upload and index a PDF, TXT, or scanned image in the left <b>Control Panel</b> to unlock 3D risk telemetry.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    doc_options = [f"{d['name']} ({d['type']})" for d in st.session_state.uploaded_docs]
    col_sel, col_btn = st.columns([4, 1.3])
    with col_sel:
        selected = st.selectbox("Target Document", doc_options, key="analysis_doc_select")
    selected_idx = doc_options.index(selected)
    selected_doc = st.session_state.uploaded_docs[selected_idx]
    cache_key = f"{selected_doc['name']}::{selected_doc['type']}"
    cached_result = st.session_state.analysis_cache.get(cache_key)

    with col_btn:
        st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
        btn_label = "Re-scan" if cached_result else "Analyze"
        run_analysis = st.button(btn_label, type="primary", use_container_width=True)

    if run_analysis:
        with st.spinner("Running deep clause & risk scan..."):
            resp, err = _api_request(
                "POST",
                "/analyze",
                timeout=120,
                json={"doc_name": selected_doc["name"], "doc_type": selected_doc["type"]},
            )
        if err:
            st.error(err)
            return
        cached_result = resp.json()
        st.session_state.analysis_cache[cache_key] = cached_result

    if not cached_result:
        st.markdown(
            f'<div class="rz-card-3d">Ready to scan <code>{html.escape(selected_doc["name"])}</code>. '
            'Click <b>Analyze</b> to generate the telemetry report.</div>',
            unsafe_allow_html=True,
        )
        return

    d = cached_result
    score = max(0, min(100, int(d.get("risk_score", 0))))
    risk_level = d.get("risk_level", "LOW")

    col_gauge, col_metrics = st.columns([1.15, 2.2])
    with col_gauge:
        _render_risk_gauge(score, risk_level)

    with col_metrics:
        r1c1, r1c2 = st.columns(2)
        with r1c1:
            st.markdown(
                f'<div class="rz-card-3d"><div class="rz-metric-label">DOCUMENT CATEGORY</div>'
                f'<div class="rz-metric-value">{html.escape(str(d.get("doc_category", "-")))}</div></div>',
                unsafe_allow_html=True,
            )
        with r1c2:
            st.markdown(
                f'<div class="rz-card-3d"><div class="rz-metric-label">WORD COUNT</div>'
                f'<div class="rz-metric-value">{int(d.get("word_count", 0)):,}</div></div>',
                unsafe_allow_html=True,
            )

        r2c1, r2c2 = st.columns(2)
        with r2c1:
            st.markdown(
                f'<div class="rz-card-3d"><div class="rz-metric-label">RISK CLASSIFICATION</div>'
                f'<div>{_render_risk_badge(risk_level)}</div></div>',
                unsafe_allow_html=True,
            )
        with r2c2:
            clause_count = len(d.get("risk_clauses") or [])
            st.markdown(
                f'<div class="rz-card-3d"><div class="rz-metric-label">FLAGGED CLAUSES</div>'
                f'<div class="rz-metric-value">{clause_count}</div></div>',
                unsafe_allow_html=True,
            )

    col_sum, col_terms = st.columns([1.3, 1])
    with col_sum:
        st.markdown('<div class="rz-section-title">Executive Summary</div>', unsafe_allow_html=True)
        st.markdown(
            f'<div class="rz-card-3d" style="color:#e5e7eb;line-height:1.55;">{html.escape(str(d.get("summary", "")))}</div>',
            unsafe_allow_html=True,
        )
    with col_terms:
        st.markdown('<div class="rz-section-title">Key Legal Terms</div>', unsafe_allow_html=True)
        terms = d.get("key_terms") or []
        if terms:
            terms_html = "".join(f'<span class="rz-tag">{html.escape(str(t))}</span>' for t in terms)
            st.markdown(f'<div class="rz-card-3d">{terms_html}</div>', unsafe_allow_html=True)
        else:
            st.info("No key terms extracted.")

    clauses = d.get("risk_clauses") or []
    recs = d.get("recommendations") or []

    col_risks, col_recs = st.columns(2)
    with col_risks:
        st.markdown(f'<div class="rz-section-title">Flagged Risk Clauses ({len(clauses)})</div>', unsafe_allow_html=True)
        if clauses:
            clause_filter = st.text_input(
                "Filter clauses",
                placeholder="Search risk clauses...",
                label_visibility="collapsed",
                key=f"clause_filter_{cache_key}",
            ).strip().lower()
            shown = [
                c for c in clauses
                if not clause_filter
                or clause_filter in str(c.get("title", "")).lower()
                or clause_filter in str(c.get("description", "")).lower()
            ]
            if not shown:
                st.info("No clauses match your filter.")
            for clause in shown:
                st.markdown(
                    f"""
                    <div class="rz-clause-card">
                        <div class="rz-clause-title">{html.escape(str(clause.get("title", "")))}</div>
                        <div class="rz-clause-desc">{html.escape(str(clause.get("description", "")))}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.success("No significant risk clauses detected.")

    with col_recs:
        st.markdown(f'<div class="rz-section-title">Remediation Checklist ({len(recs)})</div>', unsafe_allow_html=True)
        if recs:
            for idx, rec in enumerate(recs):
                checked = st.checkbox(str(rec), key=f"rec_check_{cache_key}_{idx}")
                if not checked:
                    st.markdown(
                        f'<div class="rz-rec-card">{html.escape(str(rec))}</div>',
                        unsafe_allow_html=True,
                    )
        else:
            st.info("No recommendations returned.")


def _render_sources_block(sources: list[dict]) -> None:
    if not sources:
        return
    with st.expander(f"Cited Sources ({len(sources)})", expanded=False):
        chips = []
        for s in sources:
            name = html.escape(str(s.get("doc_name", "Unknown")))
            dtype = html.escape(str(s.get("doc_type", "-")))
            chunk = html.escape(str(s.get("chunk_index", "-")))
            chips.append(f'<span class="rz-source-chip"><b>{name}</b> • {dtype} • chunk {chunk}</span>')
        st.markdown("".join(chips), unsafe_allow_html=True)


def _render_faithfulness_note(faithfulness: dict | None) -> None:
    if not isinstance(faithfulness, dict):
        return
    grounded = faithfulness.get("grounded")
    if grounded is True:
        st.markdown('<span class="rz-faith-ok">GROUNDED IN RETRIEVED SOURCES</span>', unsafe_allow_html=True)
    elif grounded is False:
        st.markdown('<span class="rz-faith-warn">PARTIALLY UNVERIFIED — CHECK SOURCES</span>', unsafe_allow_html=True)


def _submit_qa_question(question: str) -> None:
    st.session_state.qa_messages.append({"role": "user", "content": question})
    with st.spinner("Querying vector vault..."):
        resp, err = _api_request(
            "POST",
            "/query",
            timeout=90,
            json={
                "question": question,
                "session_id": st.session_state.qa_session_id,
                "department": st.session_state.department,
            },
        )
    if err:
        st.session_state.qa_messages.append({"role": "assistant", "content": err, "sources": []})
        return

    data = resp.json()
    st.session_state.qa_session_id = data.get("session_id")
    st.session_state.qa_messages.append({
        "role": "assistant",
        "content": data["answer"],
        "sources": data.get("sources", []),
        "faithfulness": data.get("faithfulness"),
    })


def _render_qa_view() -> None:
    col_head, col_reset = st.columns([5, 1.3])
    with col_head:
        st.markdown("### NEURAL COMPLIANCE Q&A")
        st.caption("Ask natural-language questions across your active department vault with grounding verification.")
    with col_reset:
        if st.button("New Chat", key="qa_reset", use_container_width=True):
            st.session_state.qa_session_id = None
            st.session_state.qa_messages = []
            st.rerun()

    if not st.session_state.qa_messages:
        st.markdown('<div class="rz-section-title">Quick Launch Prompts</div>', unsafe_allow_html=True)
        prompts = [
            "What are the key obligations in our uploaded regulations?",
            "Does our policy conflict with any regulatory requirements?",
            "What retention periods or deadlines are specified?",
        ]
        cols = st.columns(len(prompts))
        for i, prompt_text in enumerate(prompts):
            with cols[i]:
                if st.button(prompt_text, key=f"qa_starter_{i}", use_container_width=True):
                    _submit_qa_question(prompt_text)
                    st.rerun()

    for msg in st.session_state.qa_messages:
        with st.chat_message(msg["role"]):
            if msg["role"] == "assistant":
                _render_faithfulness_note(msg.get("faithfulness"))
            st.markdown(msg["content"])
            if msg["role"] == "assistant":
                _render_sources_block(msg.get("sources", []))

    question = st.chat_input("Ask a compliance question...", key="qa_chat_input")
    if question:
        _submit_qa_question(question)
        st.rerun()


def _render_gap_view() -> None:
    col_head, col_reset = st.columns([5, 1.3])
    with col_head:
        st.markdown("### POLICY VS REGULATION GAP ENGINE")
        st.caption("Cross-examine internal policies against regulatory mandates and export audit-ready reports.")
    with col_reset:
        if st.button("New Scan", key="gap_reset", use_container_width=True):
            st.session_state.gap_session_id = None
            st.session_state.gap_messages = []
            st.session_state.gap_sources = []
            st.session_state.gap_topic = ""
            st.session_state.gap_topic_input = ""
            st.session_state.gap_report_ready = False
            st.session_state.gap_export_cache = {}
            st.session_state.gap_diff_text = None
            st.rerun()

    col_topic, col_run = st.columns([4, 1.3])
    with col_topic:
        topic = st.text_input(
            "Compliance Topic",
            placeholder="e.g., Employee leave entitlement, Data breach notification, Overtime pay",
            key="gap_topic_input",
        )
    with col_run:
        st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
        run_gap = st.button("Run Gap Scan", type="primary", use_container_width=True)

    if not st.session_state.gap_report_ready:
        st.markdown('<div class="rz-section-title">Suggested Topics</div>', unsafe_allow_html=True)
        q_cols = st.columns(3)
        sample_topics = ["Employee leave entitlement", "Data privacy & retention", "Workplace safety & reporting"]
        for i, sample in enumerate(sample_topics):
            with q_cols[i]:
                if st.button(sample, key=f"gap_sample_{i}", use_container_width=True):
                    topic = sample
                    run_gap = True

    if run_gap:
        clean_topic = topic.strip()
        if not clean_topic:
            st.warning("Enter a compliance topic first.")
        else:
            st.session_state.gap_topic = clean_topic
            with st.spinner("Synthesizing cross-document gap report..."):
                resp, err = _api_request(
                    "POST",
                    "/gap-analysis",
                    timeout=120,
                    json={
                        "topic": clean_topic,
                        "session_id": st.session_state.gap_session_id,
                        "department": st.session_state.department,
                    },
                )
            if err:
                st.error(err)
            else:
                data = resp.json()
                st.session_state.gap_session_id = data.get("session_id")
                st.session_state.gap_report_ready = True
                st.session_state.gap_messages = [{"role": "assistant", "content": data["gap_analysis"]}]
                st.session_state.gap_sources = data.get("sources", [])
                st.session_state.gap_export_cache = {}
                st.session_state.gap_diff_text = None
                st.rerun()

    if not st.session_state.gap_report_ready:
        return

    st.markdown(f'<div class="rz-section-title">Gap Report — {html.escape(st.session_state.gap_topic)}</div>', unsafe_allow_html=True)

    if st.session_state.gap_sources:
        chips = "".join(
            f'<span class="rz-source-chip">{html.escape(str(s))}</span>'
            for s in st.session_state.gap_sources
        )
        with st.expander(f"Documents Analyzed ({len(st.session_state.gap_sources)})", expanded=False):
            st.markdown(chips, unsafe_allow_html=True)

    report_text = st.session_state.gap_messages[0]["content"]
    active_topic = st.session_state.gap_topic or "Compliance Gap Analysis"

    col_pdf, col_docx, col_diff = st.columns(3)
    with col_pdf:
        if "pdf" in st.session_state.gap_export_cache:
            st.download_button(
                "Download PDF",
                st.session_state.gap_export_cache["pdf"],
                "gap_analysis.pdf",
                "application/pdf",
                use_container_width=True,
            )
        elif st.button("Export PDF", use_container_width=True):
            with st.spinner("Rendering PDF..."):
                r, err = _api_request(
                    "POST",
                    "/export",
                    timeout=60,
                    json={
                        "title": f"Gap Analysis: {active_topic}",
                        "report_text": report_text,
                        "sources": st.session_state.gap_sources,
                        "format": "pdf",
                    },
                )
            if err:
                st.error(err)
            else:
                st.session_state.gap_export_cache["pdf"] = r.content
                st.rerun()

    with col_docx:
        if "docx" in st.session_state.gap_export_cache:
            st.download_button(
                "Download Word",
                st.session_state.gap_export_cache["docx"],
                "gap_analysis.docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True,
            )
        elif st.button("Export Word", use_container_width=True):
            with st.spinner("Rendering Word report..."):
                r, err = _api_request(
                    "POST",
                    "/export",
                    timeout=60,
                    json={
                        "title": f"Gap Analysis: {active_topic}",
                        "report_text": report_text,
                        "sources": st.session_state.gap_sources,
                        "format": "docx",
                    },
                )
            if err:
                st.error(err)
            else:
                st.session_state.gap_export_cache["docx"] = r.content
                st.rerun()

    with col_diff:
        policy_docs = [d["name"] for d in st.session_state.uploaded_docs if d["type"] == "policy"]
        if st.button("Version Diff", use_container_width=True, disabled=not policy_docs):
            with st.spinner("Comparing with previous report version..."):
                r, err = _api_request(
                    "POST",
                    "/diff",
                    timeout=60,
                    json={
                        "topic": active_topic,
                        "policy_doc": policy_docs[0],
                        "current_report": report_text,
                        "current_version": 999999,
                    },
                )
            if err:
                st.error(err)
            else:
                st.session_state.gap_diff_text = r.json().get("diff")

    if st.session_state.gap_diff_text:
        with st.expander("Diff vs Previous Version", expanded=True):
            st.markdown(st.session_state.gap_diff_text)

    st.divider()
    for msg in st.session_state.gap_messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    follow_up = st.chat_input(
        "Ask a follow-up about this gap report (e.g., summarize critical gaps)...",
        key="gap_chat_input",
    )
    if follow_up:
        st.session_state.gap_messages.append({"role": "user", "content": follow_up})
        with st.spinner("Analyzing follow-up..."):
            resp, err = _api_request(
                "POST",
                "/gap-analysis/chat",
                timeout=90,
                json={"question": follow_up, "session_id": st.session_state.gap_session_id},
            )
        if err:
            st.session_state.gap_messages.append({"role": "assistant", "content": err})
        else:
            st.session_state.gap_messages.append({"role": "assistant", "content": resp.json()["answer"]})
        st.rerun()


def _fetch_audit_entries(dept_filter: str) -> None:
    params = {"limit": 200}
    if dept_filter != "All":
        params["department"] = dept_filter
    resp, err = _api_request("GET", "/audit", timeout=30, params=params)
    if err:
        st.session_state.audit_entries = []
        st.session_state.audit_csv = None
        st.session_state.audit_error = err
    else:
        st.session_state.audit_entries = resp.json().get("entries", [])
        st.session_state.audit_error = None
        csv_resp, csv_err = _api_request("GET", "/audit/export-csv", timeout=30)
        st.session_state.audit_csv = csv_resp.content if (not csv_err and csv_resp is not None) else None


def _render_audit_view() -> None:
    st.markdown("### GOVERNANCE AUDIT TRAIL")
    st.caption("Immutable log of every query, gap analysis, user identity, and cited source.")

    c_dept, c_act, c_search, c_refresh = st.columns([1.4, 1.3, 2.2, 1])
    with c_dept:
        dept_filter = st.selectbox(
            "Department",
            ["All"] + DEPARTMENTS,
            format_func=lambda d: "All Departments" if d == "All" else DEPARTMENT_LABELS.get(d, d),
            key="audit_dept_filter",
        )
    with c_act:
        action_filter = st.selectbox("Action", ["All", "qa_query", "gap_analysis"], key="audit_action_filter")
    with c_search:
        search_text = st.text_input("Search", placeholder="Filter question or answer...", key="audit_search").strip().lower()
    with c_refresh:
        st.markdown("<div style='height:1.72rem'></div>", unsafe_allow_html=True)
        refresh_clicked = st.button("Refresh", use_container_width=True)

    last_dept = st.session_state.get("audit_last_dept")
    if st.session_state.audit_entries is None or refresh_clicked or last_dept != dept_filter:
        st.session_state.audit_last_dept = dept_filter
        _fetch_audit_entries(dept_filter)

    if st.session_state.audit_error:
        st.error(st.session_state.audit_error)
        return

    entries = st.session_state.audit_entries or []
    filtered = [
        e for e in entries
        if (action_filter == "All" or e.get("action") == action_filter)
        and (
            not search_text
            or search_text in str(e.get("question") or "").lower()
            or search_text in str(e.get("answer") or "").lower()
        )
    ]

    qa_count = sum(1 for e in filtered if e.get("action") == "qa_query")
    gap_count = sum(1 for e in filtered if e.get("action") == "gap_analysis")

    m1, m2, m3, m4 = st.columns([1, 1, 1, 1.2])
    with m1:
        st.markdown(
            f'<div class="rz-card-3d"><div class="rz-metric-label">VISIBLE ENTRIES</div>'
            f'<div class="rz-metric-value">{len(filtered)}</div></div>',
            unsafe_allow_html=True,
        )
    with m2:
        st.markdown(
            f'<div class="rz-card-3d"><div class="rz-metric-label">Q&A QUERIES</div>'
            f'<div class="rz-metric-value" style="color:#44d62c;">{qa_count}</div></div>',
            unsafe_allow_html=True,
        )
    with m3:
        st.markdown(
            f'<div class="rz-card-3d"><div class="rz-metric-label">GAP ANALYSES</div>'
            f'<div class="rz-metric-value" style="color:#38bdf8;">{gap_count}</div></div>',
            unsafe_allow_html=True,
        )
    with m4:
        st.markdown("<div style='height:1.15rem'></div>", unsafe_allow_html=True)
        if st.session_state.audit_csv is not None:
            st.download_button(
                "Export CSV",
                st.session_state.audit_csv,
                "audit_log.csv",
                "text/csv",
                use_container_width=True,
            )

    if not filtered:
        st.info("No audit entries match the current filters.")
        return

    table_rows = [
        {
            "Timestamp": (e.get("timestamp") or "")[:19].replace("T", " "),
            "Action": e.get("action") or "-",
            "Department": e.get("department") or "-",
            "User": e.get("user_email") or "anonymous",
            "Question / Topic": (e.get("question") or "")[:90],
        }
        for e in filtered
    ]
    st.dataframe(table_rows, use_container_width=True, hide_index=True)

    st.markdown('<div class="rz-section-title">Detailed Log Inspector</div>', unsafe_allow_html=True)
    for e in filtered[:50]:
        ts = (e.get("timestamp") or "")[:19].replace("T", " ")
        title = f"[{ts}] {e.get('action', '')} — {(e.get('question') or '')[:70]}"
        with st.expander(title):
            st.markdown(
                f"**User:** `{e.get('user_email') or 'anonymous'}` &nbsp;|&nbsp; "
                f"**Department:** `{e.get('department') or '-'}`"
            )
            st.markdown(f"**Question / Topic:** {e.get('question') or '-'}")
            st.markdown(f"**Answer:**\n\n{e.get('answer') or '-'}")
            if e.get("sources"):
                st.caption(f"Sources: {e.get('sources')}")


def _render_nav() -> str:
    cols = st.columns(len(NAV_ITEMS))
    for col, (key, label) in zip(cols, NAV_ITEMS):
        with col:
            is_active = st.session_state.active_nav == key
            if st.button(
                label,
                key=f"nav_btn_{key}",
                type="primary" if is_active else "secondary",
                use_container_width=True,
            ):
                if not is_active:
                    st.session_state.active_nav = key
                    st.rerun()
    st.markdown('<div class="rz-nav-divider"></div>', unsafe_allow_html=True)
    return st.session_state.active_nav


def main() -> None:
    _inject_styles()
    auth_enabled, user_email = _handle_auth()
    _init_state(user_email)

    backend_ok = _check_backend_health(API_ROOT)
    _render_sidebar(auth_enabled, user_email)
    _render_3d_hero(backend_ok)

    active_view = _render_nav()
    if active_view == "analysis":
        _render_analysis_view()
    elif active_view == "qa":
        _render_qa_view()
    elif active_view == "gap":
        _render_gap_view()
    else:
        _render_audit_view()


if __name__ == "__main__":
    main()