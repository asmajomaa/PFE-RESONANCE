"""
Resonance Engine v4.0 - Harvard First-Year Course Reliability Test
===================================================================
Real content from 3 Harvard first-year courses:
  1. CS50: Introduction to Computer Science
  2. Physics 15a: Introductory Mechanics and Relativity
  3. Ec10: Principles of Economics

Each course has ~20 concepts extracted from official Harvard syllabi,
spanning all cognitive levels from basic definitions to design tasks.

This simulates a real professor uploading their curriculum.
"""

import os
import sys
import time
import json
from pathlib import Path
from collections import Counter, defaultdict

sys.path.append(str(Path(__file__).parent.parent.parent))

from resoencoder.core.encoder import ResonanceEncoder, DocumentInput
from resoencoder.core.graph import ResonanceGraph

# ============================================================
# HARVARD CS50: Introduction to Computer Science
# Source: cs50.harvard.edu/x/2024/syllabus
# ============================================================
CS50 = [
    # Week 0 - Scratch (Fundamental)
    ("cs50_01", "Binary is a base-2 numeral system that computers use to represent all data as sequences of 0s and 1s."),
    ("cs50_02", "ASCII is a character encoding standard that maps numbers to letters, digits, and symbols."),
    ("cs50_03", "An algorithm is a step-by-step set of instructions for solving a problem."),
    ("cs50_04", "Abstraction is the process of simplifying complex systems by hiding unnecessary details."),
    # Week 1 - C (Procedural)
    ("cs50_05", "Write a C program that prints hello world to the terminal using the printf function."),
    ("cs50_06", "Declare an integer variable, assign it a value, and print the result using format specifiers in C."),
    ("cs50_07", "Implement a loop in C that iterates from 1 to 10 and prints each number on a new line."),
    ("cs50_08", "Use a conditional statement to check whether a user-provided integer is positive, negative, or zero."),
    # Week 2 - Arrays (Procedural/Analytical)
    ("cs50_09", "Declare an array of integers in C and write a function that computes the average of all elements."),
    ("cs50_10", "Implement a command-line argument parser that validates user input before processing."),
    ("cs50_11", "Debug a segmentation fault in a C program by using printf statements and analyzing memory access patterns."),
    # Week 3 - Algorithms (Analytical)
    ("cs50_12", "Compare the time complexity of linear search O(n) versus binary search O(log n) and explain when each is appropriate."),
    ("cs50_13", "Analyze the best-case and worst-case performance of bubble sort, selection sort, and merge sort algorithms."),
    ("cs50_14", "Explain why recursion requires a base case and how the call stack manages recursive function calls."),
    # Week 4-5 - Memory & Data Structures (Analytical/Creative)
    ("cs50_15", "Explain the difference between stack memory and heap memory and how malloc allocates dynamic memory in C."),
    ("cs50_16", "Implement a linked list data structure in C with functions to insert, search, and delete nodes."),
    ("cs50_17", "Design a hash table with separate chaining to store a dictionary of 140000 words with O(1) average lookup."),
    # Week 6-9 - Python, SQL, Web (Creative)
    ("cs50_18", "Build a web application using Flask that allows users to register, log in, and manage a portfolio of stocks."),
    ("cs50_19", "Design and implement a SQL database schema for a social media platform with users, posts, and followers."),
    ("cs50_20", "Architect a full-stack web application with HTML, CSS, JavaScript frontend and Python Flask backend that implements RESTful API endpoints."),
]

# ============================================================
# HARVARD PHYSICS 15a: Introductory Mechanics and Relativity
# Source: physics.fas.harvard.edu
# ============================================================
PHYSICS_15A = [
    # Kinematics (Fundamental)
    ("phy_01", "Displacement is the change in position of an object and is a vector quantity with both magnitude and direction."),
    ("phy_02", "Velocity is the rate of change of displacement with respect to time, measured in meters per second."),
    ("phy_03", "Acceleration is the rate of change of velocity with respect to time, measured in meters per second squared."),
    ("phy_04", "Newton's first law states that an object at rest stays at rest and an object in motion stays in motion unless acted upon by an external force."),
    # Newton's Laws (Procedural)
    ("phy_05", "Calculate the net force on a 5 kg block on a frictionless inclined plane at 30 degrees using free body diagrams."),
    ("phy_06", "Apply Newton's second law F equals ma to determine the acceleration of a system of two blocks connected by a string over a pulley."),
    ("phy_07", "Use kinematic equations to predict the range of a projectile launched at 45 degrees with an initial velocity of 20 meters per second."),
    ("phy_08", "Solve for the tension in a rope supporting a mass hanging from two strings at different angles using vector decomposition."),
    # Energy and Momentum (Procedural/Analytical)
    ("phy_09", "Apply the work-energy theorem to calculate the speed of a roller coaster at the bottom of a loop given its initial height."),
    ("phy_10", "Use conservation of momentum to analyze a perfectly inelastic collision between two objects of different masses."),
    ("phy_11", "Determine whether a collision is elastic or inelastic by comparing kinetic energy before and after the collision."),
    # Rotational Motion (Analytical)
    ("phy_12", "Analyze the rotational dynamics of a spinning disk by calculating its moment of inertia and angular acceleration under applied torque."),
    ("phy_13", "Compare the motion of a solid sphere and a hollow cylinder rolling down an incline without slipping."),
    ("phy_14", "Explain how conservation of angular momentum causes an ice skater to spin faster when pulling arms inward."),
    # Oscillations and Relativity (Analytical/Creative)
    ("phy_15", "Derive the period of a simple pendulum from first principles using the small angle approximation."),
    ("phy_16", "Analyze damped harmonic motion and determine the quality factor of an oscillating system from experimental data."),
    ("phy_17", "Explain time dilation in special relativity and calculate the elapsed time for a muon traveling at 0.99c."),
    # Experimental Design (Creative)
    ("phy_18", "Design an experiment to measure the coefficient of static friction between two surfaces with error analysis."),
    ("phy_19", "Propose a laboratory procedure to verify conservation of energy using a pendulum and photogate sensors."),
    ("phy_20", "Construct a computational model in Python that simulates planetary orbits using numerical integration of gravitational forces."),
]

# ============================================================
# HARVARD EC10: Principles of Economics
# Source: economics.fas.harvard.edu
# ============================================================
EC10 = [
    # Basic Concepts (Fundamental)
    ("ec10_01", "Scarcity is the fundamental economic problem that arises because human wants are unlimited but resources are finite."),
    ("ec10_02", "Opportunity cost is the value of the next best alternative that must be forgone when making a choice."),
    ("ec10_03", "Supply is the quantity of a good that producers are willing to sell at various prices during a given time period."),
    ("ec10_04", "Demand is the quantity of a good that consumers are willing to buy at various prices during a given time period."),
    ("ec10_05", "GDP or Gross Domestic Product is the total market value of all final goods and services produced within a country in a year."),
    # Application (Procedural)
    ("ec10_06", "Calculate the equilibrium price and quantity in a market given linear supply and demand equations."),
    ("ec10_07", "Use the multiplier effect formula to determine the total change in GDP from an initial government spending increase of 100 billion dollars."),
    ("ec10_08", "Compute the consumer price index and inflation rate given a basket of goods with changing prices over two years."),
    ("ec10_09", "Apply the concept of price elasticity of demand to predict how a 10 percent tax on sugary beverages affects consumption."),
    # Analysis (Analytical)
    ("ec10_10", "Analyze how a minimum wage increase above equilibrium creates a surplus of labor and its differential impact across industries."),
    ("ec10_11", "Compare the effectiveness of fiscal policy versus monetary policy in combating a recession using the IS-LM model."),
    ("ec10_12", "Evaluate the trade-offs between inflation and unemployment as described by the Phillips Curve and explain its limitations."),
    ("ec10_13", "Examine the causes and consequences of the 2008 global financial crisis through the lens of moral hazard and systemic risk."),
    # Evaluation and Synthesis (Creative)
    ("ec10_14", "Critique the assumptions of perfect competition and explain how market power in oligopolistic industries leads to deadweight loss."),
    ("ec10_15", "Design a carbon tax policy proposal that balances environmental sustainability with economic growth, including revenue recycling mechanisms."),
    ("ec10_16", "Propose a framework for evaluating universal basic income using utilitarian, Rawlsian, and libertarian perspectives on justice."),
    ("ec10_17", "Construct an economic model to predict the impact of artificial intelligence automation on labor markets across different skill levels."),
]


def run_harvard_test():
    print("=" * 70)
    print("RESONANCE ENGINE v4.0 - HARVARD FIRST-YEAR RELIABILITY TEST")
    print("=" * 70)

    # 1. Init
    t0 = time.time()
    encoder = ResonanceEncoder()
    print(f"Encoder loaded in {time.time()-t0:.1f}s")

    # 2. Build all docs
    all_courses = {
        "CS50 (Computer Science)": CS50,
        "Physics 15a (Mechanics)": PHYSICS_15A,
        "Ec10 (Economics)": EC10,
    }

    all_docs = []
    doc_course = {}
    for course_name, concepts in all_courses.items():
        for doc_id, text in concepts:
            all_docs.append(DocumentInput(text=text, id=doc_id, metadata={"course": course_name}))
            doc_course[doc_id] = course_name

    print(f"\nTotal concepts: {len(all_docs)} across {len(all_courses)} Harvard courses")

    # 3. Encode
    print("\nEncoding all concepts...")
    t0 = time.time()
    sigs = encoder.encode_documents(all_docs, show_progress=True)
    enc_time = time.time() - t0
    print(f"Encoding done in {enc_time:.1f}s ({len(all_docs)/enc_time:.1f} concepts/sec)")

    # 4. Classification Report
    print("\n" + "=" * 70)
    print("CLASSIFICATION REPORT")
    print("=" * 70)

    course_bands = defaultdict(Counter)
    sig_map = {}
    for sig in sigs:
        course = doc_course[sig.id]
        band = sig.primary_concept
        conf = max(sig.concept_distribution.values())
        course_bands[course][band] += 1
        sig_map[sig.id] = sig
        print(f"  {sig.id:>8} | {band:<13} | conf={conf:.0%} | {sig.metadata.get('course','')[:15]}")

    print("\n--- Band Distribution Per Course ---")
    for course, counts in course_bands.items():
        total = sum(counts.values())
        parts = []
        for b in ["fundamental", "procedural", "analytical", "applicative", "creative"]:
            c = counts.get(b, 0)
            pct = c/total*100
            parts.append(f"{b[:4]}={c}({pct:.0f}%)")
        print(f"  {course}:")
        print(f"    {' | '.join(parts)}")

    # 5. Build Graph
    print("\n" + "=" * 70)
    print("GRAPH RELIABILITY TEST")
    print("=" * 70)

    graph = ResonanceGraph(resonance_dim=384)
    graph.add_nodes_batch(sigs)

    # 6. Connection Analysis
    same_band = 0
    cross_band = 0
    same_course = 0
    cross_course = 0
    total_edges = 0

    for i, sig in enumerate(sigs):
        neighbors = graph.get_neighbors(i)
        for edge in neighbors:
            tid = edge["target"]
            tsig = sigs[tid]
            total_edges += 1
            if sig.primary_concept == tsig.primary_concept:
                same_band += 1
            else:
                cross_band += 1
            if doc_course[sig.id] == doc_course[tsig.id]:
                same_course += 1
            else:
                cross_course += 1

    print(f"\nTotal edges: {total_edges}")
    if total_edges > 0:
        print(f"  Same-band:   {same_band} ({same_band/total_edges:.0%})")
        print(f"  Cross-band:  {cross_band} ({cross_band/total_edges:.0%})")
        print(f"  Same-course: {same_course} ({same_course/total_edges:.0%})")
        print(f"  Cross-course:{cross_course} ({cross_course/total_edges:.0%})")

    # 7. Spot Check: do fundamentals connect to fundamentals?
    print("\n--- Spot Checks ---")
    spot_checks = [
        ("cs50_01", "CS50 basic binary definition"),
        ("cs50_17", "CS50 hash table design"),
        ("phy_01", "Physics displacement definition"),
        ("phy_20", "Physics computational model"),
        ("ec10_01", "Econ scarcity definition"),
        ("ec10_17", "Econ AI labor model"),
    ]
    for doc_id, label in spot_checks:
        sig = sig_map[doc_id]
        idx = next(i for i, s in enumerate(sigs) if s.id == doc_id)
        neighbors = graph.get_neighbors(idx)
        top3 = sorted(neighbors, key=lambda e: e["weight"], reverse=True)[:3]
        conn_str = ", ".join([f"{sigs[e['target']].id}({sigs[e['target']].primary_concept[:4]},{e['weight']:.2f})" for e in top3])
        print(f"  {label}")
        print(f"    Band: {sig.primary_concept} | Top connections: {conn_str}")

    # 8. Average confidence
    all_confs = [max(s.concept_distribution.values()) for s in sigs]
    avg_conf = sum(all_confs) / len(all_confs)
    min_conf = min(all_confs)
    max_conf = max(all_confs)

    # 9. Final Verdict
    print("\n" + "=" * 70)
    print("FINAL VERDICT")
    print("=" * 70)
    diversity = len(set(s.primary_concept for s in sigs))
    print(f"  Band diversity:     {diversity}/5 bands active")
    print(f"  Avg confidence:     {avg_conf:.0%}")
    print(f"  Min confidence:     {min_conf:.0%}")
    print(f"  Max confidence:     {max_conf:.0%}")
    if total_edges > 0:
        band_ratio = same_band / total_edges
        print(f"  Band clustering:    {band_ratio:.0%} same-band edges")
        if band_ratio >= 0.5:
            print("  >> PASS: Strong pedagogical clustering.")
        elif band_ratio >= 0.3:
            print("  >> ACCEPTABLE: Moderate clustering. More training data recommended.")
        else:
            print("  >> FAIL: Weak clustering. Retraining needed.")
    print(f"  Encoding speed:     {len(all_docs)/enc_time:.0f} concepts/sec")
    print("\nHarvard reliability test complete.")

    # 10. Save results for analysis
    results = {
        "total_concepts": len(all_docs),
        "encoding_time_sec": round(enc_time, 2),
        "total_edges": total_edges,
        "same_band_pct": round(same_band/total_edges*100, 1) if total_edges > 0 else 0,
        "band_diversity": diversity,
        "avg_confidence": round(avg_conf, 3),
        "course_distributions": {k: dict(v) for k, v in course_bands.items()},
    }
    out_path = Path("data/harvard_test_results.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nResults saved to {out_path}")

if __name__ == "__main__":
    run_harvard_test()
