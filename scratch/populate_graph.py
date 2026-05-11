"""
Populate the Resonance Graph with real educational content.
Injects 5 diverse physics nodes to build a connected knowledge graph.
"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import requests, os, time
from dotenv import load_dotenv
load_dotenv()

API_URL = "http://localhost:8000"
JULES_TOKEN = os.getenv("JULES_API_KEY", "")
HEADERS = {"X-Jules-Token": JULES_TOKEN, "Content-Type": "application/json"}

CONTENT = [
    {
        "title": "Introduction to Classical Mechanics",
        "text": """Classical mechanics is the branch of physics that deals with the motion of bodies under the influence of forces. 
        Founded by Isaac Newton in the 17th century, it provides the foundation for understanding everyday physical phenomena.
        Newton's three laws of motion form the core: (1) An object at rest stays at rest unless acted on by a force,
        (2) Force equals mass times acceleration (F=ma), and (3) Every action has an equal and opposite reaction.
        These principles govern everything from planetary orbits to engineering structures. Classical mechanics uses 
        concepts like velocity, acceleration, momentum, and energy to describe and predict motion. While superseded by 
        quantum mechanics at atomic scales and relativity at high speeds, classical mechanics remains essential for 
        engineering, aerospace, and daily life applications.""",
        "content_type": "theory"
    },
    {
        "title": "Thermodynamics and Heat Transfer",
        "text": """Thermodynamics is the study of heat, energy, and work in physical systems. The four laws of thermodynamics 
        govern all thermal processes: The zeroth law establishes thermal equilibrium, the first law states that energy 
        is conserved (neither created nor destroyed), the second law introduces entropy and states that disorder in an 
        isolated system always increases, and the third law states that entropy approaches zero as temperature approaches 
        absolute zero. Heat transfer occurs through three mechanisms: conduction (direct molecular contact), convection 
        (fluid motion), and radiation (electromagnetic waves). Applications include engine design, refrigeration, 
        climate science, and materials engineering. Key concepts include specific heat capacity, latent heat, 
        Carnot efficiency, and the ideal gas law (PV=nRT).""",
        "content_type": "theory"
    },
    {
        "title": "Electromagnetism and Maxwell's Equations",
        "text": """Electromagnetism describes the interaction between electric charges and magnetic fields. James Clerk Maxwell 
        unified electricity and magnetism into four elegant equations: Gauss's law for electricity (electric flux through 
        a closed surface equals enclosed charge divided by permittivity), Gauss's law for magnetism (no magnetic monopoles 
        exist), Faraday's law of induction (changing magnetic field creates electric field), and Ampere-Maxwell law 
        (electric current and changing electric field create magnetic field). These equations predict electromagnetic 
        waves traveling at the speed of light, unifying optics with electromagnetism. Applications span electric motors, 
        generators, transformers, radio communication, fiber optics, and all modern electronics. Coulomb's law, 
        Lorentz force, and electromagnetic induction are fundamental tools for problem-solving.""",
        "content_type": "theory"
    },
    {
        "title": "Quantum Mechanics Foundations",
        "text": """Quantum mechanics describes the behavior of matter and energy at the atomic and subatomic scale. 
        Unlike classical physics, quantum mechanics reveals that particles exhibit wave-particle duality, existing as 
        probability distributions rather than definite positions. Key principles include Heisenberg's uncertainty principle 
        (you cannot simultaneously know exact position and momentum), Schrodinger's wave equation (describes quantum states), 
        and quantum superposition (particles exist in multiple states simultaneously until measured). Quantum entanglement 
        connects particles so measuring one instantly affects the other regardless of distance. The Pauli exclusion 
        principle explains electron shell configurations and the periodic table. Applications include semiconductors, 
        lasers, MRI machines, quantum computing, and cryptography. The Copenhagen interpretation and many-worlds 
        interpretation offer competing frameworks for understanding measurement.""",
        "content_type": "theory"
    },
    {
        "title": "Special Relativity and Space-Time",
        "text": """Einstein's special relativity, published in 1905, revolutionized our understanding of space, time, and energy.
        Built on two postulates — the laws of physics are the same in all inertial reference frames, and the speed of light 
        is constant regardless of the observer's motion — it reveals profound consequences. Time dilation means moving clocks 
        run slower. Length contraction means moving objects are shorter in their direction of motion. The famous equation 
        E=mc^2 shows mass-energy equivalence, demonstrating that a small amount of mass contains enormous energy. The 
        Lorentz transformation equations mathematically relate measurements between different reference frames. Relativistic 
        momentum increases without bound as speed approaches light speed, making it impossible for massive objects to reach c. 
        GPS satellites must account for relativistic effects to maintain accuracy. Special relativity leads naturally to 
        general relativity, which describes gravity as curvature of spacetime.""",
        "content_type": "theory"
    },
]

print(f"[INFO] Ingesting {len(CONTENT)} educational nodes...")
print(f"[INFO] Jules Token: {JULES_TOKEN[:10]}...")

for i, item in enumerate(CONTENT):
    print(f"\n[{i+1}/{len(CONTENT)}] Ingesting: {item['title']}")
    r = requests.post(f"{API_URL}/ingest", headers=HEADERS, json=item)
    if r.status_code == 200:
        data = r.json()
        print(f"   [OK] Node ID: {data.get('node_id')} | {data.get('message')}")
    else:
        print(f"   [FAIL] {r.status_code}: {r.text[:100]}")
    time.sleep(0.5)

# Verify graph
print(f"\n[VERIFY] Checking graph...")
r = requests.get(f"{API_URL}/graph")
d = r.json()
print(f"   Nodes: {len(d.get('nodes', []))}")
print(f"   Links: {len(d.get('links', []))}")
for n in d.get("nodes", []):
    print(f"     - Node {n['id']}: {n['label']} (band: {n.get('band','?')})")
print("\n[DONE] Graph populated!")
