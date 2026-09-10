"""
scripts/run_recalibration.py
============================
Generate calibration data from Bloom's taxonomy examples,
run all calibration methods, save the best one.
"""
import sys
import json
import warnings
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
warnings.filterwarnings("ignore")

CALIBRATION_TEXTS = {
    "fundamental": [
        "Define the concept of velocity in physics",
        "What is the definition of photosynthesis",
        "List the basic elements of a cell",
        "Describe the main characteristics of mammals",
        "Recall the facts about the periodic table",
        "State the rule for adding fractions",
        "Recognize the pattern in prime numbers",
        "Name the parts of the human digestive system",
        "Identify the key components of DNA",
        "What are the properties of water",
        "Describe what an atom is",
        "Define osmosis in biology",
        "List the planets in our solar system",
        "What is the meaning of democracy",
        "Identify the three states of matter",
        "State Newtons first law of motion",
        "Recall the formula for area of a circle",
        "What is the definition of a polynomial",
        "Name the primary colors of light",
        "Describe the structure of an amino acid",
        "Define what a chemical bond is",
        "List the types of rocks in geology",
        "What is the basic unit of life",
        "Identify the components of blood",
        "State the law of conservation of energy",
        "Recall the stages of mitosis",
        "Define entropy in thermodynamics",
        "What is the meaning of pH in chemistry",
        "List the electromagnetic spectrum bands",
        "Describe what gravity is",
        "Name the organelles in a eukaryotic cell",
        "What is the definition of an ecosystem",
        "Identify the layers of the atmosphere",
        "State the ideal gas law",
        "Define what a genome is",
        "Recall the order of operations in mathematics",
        "What are the characteristics of a virus",
        "List the noble gases",
        "Describe the water cycle",
        "Name the four nucleotide bases in DNA",
        "Define kinetic energy",
        "What is a catalyst in chemistry",
        "Identify the parts of a flower",
        "State the Pythagorean theorem",
        "Recall the classification of living organisms",
        "What is the definition of wavelength",
        "List the types of chemical reactions",
        "Describe what a vector is in mathematics",
        "Define the term isotope",
        "What are the fundamental forces of nature",
    ],
    "foundational": [
        "Explain why plants need sunlight for growth",
        "Understand the relationship between voltage and current",
        "Summarize the process of cellular respiration",
        "Interpret the results of the pH test",
        "Explain the significance of the water cycle",
        "Paraphrase the central dogma of molecular biology",
        "Understand how vaccines work in the immune system",
        "Describe in your own words how natural selection operates",
        "Explain the concept of supply and demand",
        "Summarize the key ideas of evolution",
        "Understand why metals conduct electricity",
        "Explain the greenhouse effect in simple terms",
        "Interpret a velocity-time graph",
        "Understand the purpose of control variables in experiments",
        "Explain why ice floats on water",
        "Summarize how the heart pumps blood",
        "Understand the difference between speed and velocity",
        "Explain the role of enzymes in digestion",
        "Describe how tectonic plates cause earthquakes",
        "Understand the concept of half-life in radioactivity",
        "Explain why biodiversity is important",
        "Summarize the principles of thermodynamics",
        "Understand how antibiotics work against bacteria",
        "Explain the difference between series and parallel circuits",
        "Describe the importance of the ozone layer",
        "Understand why some materials are magnetic",
        "Explain how photosynthesis converts light to energy",
        "Summarize the structure and function of proteins",
        "Understand the concept of chemical equilibrium",
        "Explain why we have seasons on Earth",
        "Describe how the nervous system transmits signals",
        "Understand the principles behind chromatography",
        "Explain the concept of genetic inheritance",
        "Summarize how sound waves travel through different media",
        "Understand why acid rain is harmful to the environment",
        "Explain the relationship between genotype and phenotype",
        "Describe the process of osmosis in living cells",
        "Understand how nuclear power plants generate electricity",
        "Explain the concept of momentum conservation",
        "Summarize the function of the lymphatic system",
        "Understand the basics of plate tectonics theory",
        "Explain how catalysts speed up chemical reactions",
        "Describe the role of ribosomes in protein synthesis",
        "Understand the concept of refraction of light",
        "Explain why genetic diversity matters for species survival",
        "Summarize the carbon cycle and its importance",
        "Understand how hormones regulate body functions",
        "Explain the difference between ionic and covalent bonds",
        "Describe how fossils provide evidence for evolution",
        "Understand the relationship between frequency and wavelength",
    ],
    "applied": [
        "Calculate the velocity of a falling object after 3 seconds",
        "Apply the quadratic formula to solve x squared minus 5x plus 6 equals zero",
        "Use Ohms law to find the resistance in the circuit",
        "Solve the system of equations using substitution method",
        "Demonstrate how to balance the chemical equation",
        "Apply the ideal gas law to find the pressure",
        "Calculate the molarity of a sodium chloride solution",
        "Use the Pythagorean theorem to find the hypotenuse",
        "Apply integration to find the area under the curve",
        "Solve for the unknown angle using trigonometric ratios",
        "Calculate the gravitational potential energy of the object",
        "Use Newtons second law to determine the acceleration",
        "Apply the Henderson-Hasselbalch equation to find pH",
        "Solve the differential equation using separation of variables",
        "Calculate the expected value of the probability distribution",
        "Use the Nernst equation to find the cell potential",
        "Apply matrix multiplication to solve the linear system",
        "Calculate the half-life given the decay constant",
        "Use Kirchhoffs laws to analyze the circuit",
        "Solve for equilibrium concentrations using ICE tables",
        "Calculate the work done by a force over a distance",
        "Apply the chain rule to differentiate the composite function",
        "Use Beer-Lambert law to determine concentration from absorbance",
        "Solve the heat transfer equation for final temperature",
        "Calculate the frequency of light given its wavelength",
        "Apply stoichiometry to find the limiting reagent",
        "Use statistical methods to find the standard deviation",
        "Calculate the electric field strength between two charges",
        "Apply the binomial theorem to expand the expression",
        "Solve for the current in a parallel circuit",
        "Calculate the specific heat capacity from experimental data",
        "Use dimensional analysis to convert units",
        "Apply the power rule to find the derivative",
        "Calculate the osmotic pressure of the solution",
        "Use the wave equation to find the speed of sound",
        "Apply conservation of momentum to the collision problem",
        "Calculate the pH of a buffer solution after adding acid",
        "Use regression analysis to fit the experimental data",
        "Solve the projectile motion equations for maximum height",
        "Calculate the magnetic flux through the coil",
        "Apply Gausss law to find the electric field",
        "Use Le Chateliers principle to predict equilibrium shift",
        "Calculate the escape velocity from the planets surface",
        "Apply the first law of thermodynamics to the system",
        "Solve for the eigenvalues of the matrix",
        "Calculate the rate constant from Arrhenius equation",
        "Use the Bernoulli equation to find fluid velocity",
        "Apply Fourier analysis to decompose the signal",
        "Calculate the moment of inertia of the rotating body",
        "Use titration data to determine the unknown concentration",
    ],
    "analytical": [
        "Analyze the relationship between temperature and reaction rate",
        "Compare and contrast mitosis and meiosis",
        "Examine the structure of the argument for climate change",
        "Differentiate between correlation and causation in the study",
        "Investigate the mechanism of enzyme inhibition",
        "Break down the problem into component forces",
        "Determine the correlation between income and education level",
        "Categorize the different types of chemical bonds",
        "Analyze the error sources in the experimental procedure",
        "Compare the properties of acids and bases",
        "Examine why the reaction reached equilibrium at this point",
        "Differentiate between renewable and non-renewable energy",
        "Investigate the factors affecting population growth",
        "Analyze the spectral data to identify the compound",
        "Compare the efficiency of different sorting algorithms",
        "Examine the evolutionary relationship between species",
        "Determine which variables are confounding the results",
        "Categorize the organisms according to their trophic level",
        "Analyze the phase diagram for water",
        "Compare gravitational and electromagnetic forces",
        "Examine the strengths and weaknesses of the experimental design",
        "Differentiate between endothermic and exothermic reactions",
        "Investigate how pH affects enzyme activity",
        "Analyze the trends in the periodic table",
        "Compare classical and quantum mechanical models of the atom",
        "Examine the impact of deforestation on biodiversity",
        "Determine the rate-limiting step in the mechanism",
        "Categorize types of electromagnetic radiation by energy",
        "Analyze the statistical significance of the results",
        "Compare aerobic and anaerobic respiration pathways",
        "Examine the assumptions underlying the model",
        "Differentiate between accuracy and precision in measurements",
        "Investigate the relationship between structure and function in proteins",
        "Analyze the cost-benefit tradeoffs of the two approaches",
        "Compare the mechanisms of action of different drug classes",
        "Examine why certain materials are better conductors than others",
        "Determine the order of the chemical reaction from data",
        "Categorize the types of genetic mutations",
        "Analyze the feedback loops in the climate system",
        "Compare the predictions of two competing theories",
        "Examine the ethical implications of genetic engineering",
        "Differentiate between Type I and Type II errors",
        "Investigate the causes of antibiotic resistance",
        "Analyze the energy flow through the food web",
        "Compare the structural differences between DNA and RNA",
        "Examine the boundary conditions of the differential equation",
        "Determine the significance of the p-value in context",
        "Categorize the types of isomers in organic chemistry",
        "Analyze the stability of the equilibrium point",
        "Compare the effectiveness of different experimental protocols",
    ],
    "creative": [
        "Design a new experiment to test the hypothesis about plant growth",
        "Create an original model of ecosystem dynamics",
        "Propose an alternative strategy for reducing carbon emissions",
        "Develop a comprehensive plan for sustainable water management",
        "Formulate a hypothesis about the origin of dark matter",
        "Construct a framework for evaluating educational technologies",
        "Generate a creative approach to solving the protein folding problem",
        "Build a prototype that demonstrates renewable energy harvesting",
        "Synthesize findings from multiple studies into a unified theory",
        "Invent a novel drug delivery mechanism for targeted therapy",
        "Design a machine learning pipeline for genomic data analysis",
        "Create a new algorithm for optimizing network traffic",
        "Propose a research methodology to study ocean acidification",
        "Develop an innovative approach to waste recycling",
        "Formulate a mathematical model for predicting epidemic spread",
        "Construct a nanoscale device for detecting pollutants",
        "Generate novel hypotheses about consciousness from neuroscience data",
        "Design a curriculum that integrates multiple STEM disciplines",
        "Create a simulation of gravitational wave detection",
        "Propose modifications to the existing protocol to improve yield",
        "Develop a new classification system for exoplanets",
        "Formulate an original proof for the mathematical theorem",
        "Construct a synthetic biological circuit with novel functionality",
        "Generate a predictive model for climate change impacts",
        "Design a robotic system for deep sea exploration",
        "Create an interdisciplinary framework combining physics and biology",
        "Propose a new mechanism for quantum error correction",
        "Develop a strategy for preserving endangered species habitats",
        "Formulate a theory explaining the observed anomaly in the data",
        "Construct a virtual reality simulation for molecular visualization",
        "Design an adaptive learning system based on cognitive science",
        "Create a novel composite material with specific properties",
        "Propose an experimental setup to verify quantum entanglement",
        "Develop a bioinformatics tool for analyzing gene expression",
        "Formulate a policy recommendation based on environmental data",
        "Generate a computational model of neural network plasticity",
        "Design a microfluidic device for rapid diagnostic testing",
        "Create an optimization algorithm for resource allocation",
        "Propose a new approach to carbon capture and storage",
        "Develop a framework for assessing technology readiness levels",
        "Formulate a plan for integrating AI into scientific research",
        "Construct a database schema for managing research datasets",
        "Generate innovative solutions for urban heat island mitigation",
        "Design a feedback control system for autonomous vehicles",
        "Create a comprehensive model of cellular metabolism",
        "Propose a novel architecture for quantum computing systems",
        "Develop an assessment rubric for evaluating creative thinking",
        "Formulate a strategy for combating misinformation in science",
        "Construct a decision support system for clinical diagnosis",
        "Design a sustainable building using biomimicry principles",
    ],
}

LABELS = ["fundamental", "foundational", "applied", "analytical", "creative"]
METHODS = ["temperature", "classwise_isotonic", "dirichlet", "ensemble"]


def main():
    lab_idx = {l: i for i, l in enumerate(LABELS)}

    # Collect all texts and labels
    all_texts, all_labels = [], []
    for band, texts in CALIBRATION_TEXTS.items():
        for t in texts:
            all_texts.append(t)
            all_labels.append(lab_idx[band])

    print(f"Total calibration samples: {len(all_texts)}")
    print(f"Per band: { {b: len(ts) for b, ts in CALIBRATION_TEXTS.items()} }")

    # Load SetFit model
    from setfit import SetFitModel
    print("\nLoading SetFit model...")
    model = SetFitModel.from_pretrained("models/setfit_resonance_v1")

    # Get predictions
    print("Running inference...")
    raw_probs = np.array(model.predict_proba(all_texts), dtype=np.float32)
    y = np.array(all_labels, dtype=np.int64)

    preds = np.argmax(raw_probs, axis=1)
    raw_acc = float((preds == y).mean())
    print(f"Raw accuracy: {raw_acc:.4f}")

    # Shuffle and split 70/30
    np.random.seed(42)
    idx = np.random.permutation(len(all_texts))
    split = int(0.7 * len(idx))
    cal_idx, test_idx = idx[:split], idx[split:]

    cal_probs, cal_y = raw_probs[cal_idx], y[cal_idx]
    test_probs, test_y = raw_probs[test_idx], y[test_idx]

    # Convert to logits
    cal_logits = np.log(np.clip(cal_probs, 1e-10, None)).astype(np.float32)
    test_logits = np.log(np.clip(test_probs, 1e-10, None)).astype(np.float32)

    # Uncalibrated metrics
    from resoencoder.core.calibration import (
        CalibrationPipelineV2, CalibrationConfig, MetricsEngine
    )
    metrics = MetricsEngine(num_bins=10, binning="equal_mass")
    base_stats = metrics.compute(test_probs, test_y)
    print(f"\nUncalibrated test ECE: {base_stats.ece:.4f}")
    cw = {LABELS[k]: round(v, 4) for k, v in base_stats.classwise_ece.items()}
    print(f"Uncalibrated classwise ECE: {cw}")

    # Try all methods
    print("\n--- Calibration Methods ---")
    results = []
    for method in METHODS:
        try:
            cfg = CalibrationConfig(
                method=method, validation_split=0.2,
                temperature_epochs=200, ece_bins=10,
            )
            pipe = CalibrationPipelineV2(cfg, num_classes=len(LABELS), device="cpu")
            pipe.fit(cal_logits, cal_y)
            cal_out, _ = pipe.calibrate(test_logits)
            m = metrics.compute(cal_out, test_y)
            acc = float((np.argmax(cal_out, axis=1) == test_y).mean())
            results.append((method, m.ece, m.nll, acc, pipe, m))
            print(f"  {method:20s} | test ECE={m.ece:.4f} | NLL={m.nll:.4f} | acc={acc:.4f}")
        except Exception as e:
            print(f"  {method:20s} | FAILED: {str(e)[:80]}")

    if not results:
        print("No calibrator succeeded.")
        sys.exit(1)

    # Pick best by ECE
    best = min(results, key=lambda r: r[1])
    method, ece, nll, acc, pipe, m = best
    print(f"\n{'='*60}")
    print(f"BEST: {method}  (test ECE {ece:.4f} vs uncalibrated {base_stats.ece:.4f})")
    cw_best = {LABELS[k]: round(v, 4) for k, v in m.classwise_ece.items()}
    print(f"Classwise ECE: {cw_best}")
    print(f"{'='*60}")

    # Save
    out_dir = Path("models/setfit_calibration_v1")
    pipe.save(str(out_dir))
    with open(out_dir / "labels.json", "w") as f:
        json.dump(LABELS, f)
    stray = out_dir / "temperature.npy"
    if stray.exists():
        stray.unlink()
    print(f"\nSaved calibrator to {out_dir} (method={method})")


if __name__ == "__main__":
    main()
