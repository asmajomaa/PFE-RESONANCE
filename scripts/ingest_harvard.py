import requests
import sys
import os
from pathlib import Path

# Data from test_harvard.py for ingestion
CS50 = [
    ("cs50_01", "Binary is a base-2 numeral system that computers use to represent all data as sequences of 0s and 1s."),
    ("cs50_02", "ASCII is a character encoding standard that maps numbers to letters, digits, and symbols."),
    ("cs50_03", "An algorithm is a step-by-step set of instructions for solving a problem."),
    ("cs50_04", "Abstraction is the process of simplifying complex systems by hiding unnecessary details."),
    ("cs50_05", "Write a C program that prints hello world to the terminal using the printf function."),
    ("cs50_06", "Declare an integer variable, assign it a value, and print the result using format specifiers in C."),
    ("cs50_07", "Implement a loop in C that iterates from 1 to 10 and prints each number on a new line."),
    ("cs50_08", "Use a conditional statement to check whether a user-provided integer is positive, negative, or zero."),
    ("cs50_09", "Declare an array of integers in C and write a function that computes the average of all elements."),
    ("cs50_10", "Implement a command-line argument parser that validates user input before processing."),
    ("cs50_11", "Debug a segmentation fault in a C program by using printf statements and analyzing memory access patterns."),
    ("cs50_12", "Compare the time complexity of linear search O(n) versus binary search O(log n) and explain when each is appropriate."),
    ("cs50_13", "Analyze the best-case and worst-case performance of bubble sort, selection sort, and merge sort algorithms."),
    ("cs50_14", "Explain why recursion requires a base case and how the call stack manages recursive function calls."),
    ("cs50_15", "Explain the difference between stack memory and heap memory and how malloc allocates dynamic memory in C."),
    ("cs50_16", "Implement a linked list data structure in C with functions to insert, search, and delete nodes."),
    ("cs50_17", "Design a hash table with separate chaining to store a dictionary of 140000 words with O(1) average lookup."),
    ("cs50_18", "Build a web application using Flask that allows users to register, log in, and manage a portfolio of stocks."),
    ("cs50_19", "Design and implement a SQL database schema for a social media platform with users, posts, and followers."),
    ("cs50_20", "Architect a full-stack web application with HTML, CSS, JavaScript frontend and Python Flask backend that implements RESTful API endpoints."),
]

PHYSICS_15A = [
    ("phy_01", "Displacement is the change in position of an object and is a vector quantity with both magnitude and direction."),
    ("phy_02", "Velocity is the rate of change of displacement with respect to time, measured in meters per second."),
    ("phy_03", "Acceleration is the rate of change of velocity with respect to time, measured in meters per second squared."),
    ("phy_04", "Newton's first law states that an object at rest stays at rest and an object in motion stays in motion unless acted upon by an external force."),
    ("phy_05", "Calculate the net force on a 5 kg block on a frictionless inclined plane at 30 degrees using free body diagrams."),
    ("phy_06", "Apply Newton's second law F equals ma to determine the acceleration of a system of two blocks connected by a string over a pulley."),
    ("phy_07", "Use kinematic equations to predict the range of a projectile launched at 45 degrees with an initial velocity of 20 meters per second."),
    ("phy_08", "Solve for the tension in a rope supporting a mass hanging from two strings at different angles using vector decomposition."),
    ("phy_09", "Apply the work-energy theorem to calculate the speed of a roller coaster at the bottom of a loop given its initial height."),
    ("phy_10", "Use conservation of momentum to analyze a perfectly inelastic collision between two objects of different masses."),
    ("phy_11", "Determine whether a collision is elastic or inelastic by comparing kinetic energy before and after the collision."),
    ("phy_12", "Analyze the rotational dynamics of a spinning disk by calculating its moment of inertia and angular acceleration under applied torque."),
    ("phy_13", "Compare the motion of a solid sphere and a hollow cylinder rolling down an incline without slipping."),
    ("phy_14", "Explain how conservation of angular momentum causes an ice skater to spin faster when pulling arms inward."),
    ("phy_15", "Derive the period of a simple pendulum from first principles using the small angle approximation."),
    ("phy_16", "Analyze damped harmonic motion and determine the quality factor of an oscillating system from experimental data."),
    ("phy_17", "Explain time dilation in special relativity and calculate the elapsed time for a muon traveling at 0.99c."),
    ("phy_18", "Design an experiment to measure the coefficient of static friction between two surfaces with error analysis."),
    ("phy_19", "Propose a laboratory procedure to verify conservation of energy using a pendulum and photogate sensors."),
    ("phy_20", "Construct a computational model in Python that simulates planetary orbits using numerical integration of gravitational forces."),
]

EC10 = [
    ("ec10_01", "Scarcity is the fundamental economic problem that arises because human wants are unlimited but resources are finite."),
    ("ec10_02", "Opportunity cost is the value of the next best alternative that must be forgone when making a choice."),
    ("ec10_03", "Supply is the quantity of a good that producers are willing to sell at various prices during a given time period."),
    ("ec10_04", "Demand is the quantity of a good that consumers are willing to buy at various prices during a given time period."),
    ("ec10_05", "GDP or Gross Domestic Product is the total market value of all final goods and services produced within a country in a year."),
    ("ec10_06", "Calculate the equilibrium price and quantity in a market given linear supply and demand equations."),
    ("ec10_07", "Use the multiplier effect formula to determine the total change in GDP from an initial government spending increase of 100 billion dollars."),
    ("ec10_08", "Compute the consumer price index and inflation rate given a basket of goods with changing prices over two years."),
    ("ec10_09", "Apply the concept of price elasticity of demand to predict how a 10 percent tax on sugary beverages affects consumption."),
    ("ec10_10", "Analyze how a minimum wage increase above equilibrium creates a surplus of labor and its differential impact across industries."),
    ("ec10_11", "Compare the effectiveness of fiscal policy versus monetary policy in combating a recession using the IS-LM model."),
    ("ec10_12", "Evaluate the trade-offs between inflation and unemployment as described by the Phillips Curve and explain its limitations."),
    ("ec10_13", "Examine the causes and consequences of the 2008 global financial crisis through the lens of moral hazard and systemic risk."),
    ("ec10_14", "Critique the assumptions of perfect competition and explain how market power in oligopolistic industries leads to deadweight loss."),
    ("ec10_15", "Design a carbon tax policy proposal that balances environmental sustainability with economic growth, including revenue recycling mechanisms."),
    ("ec10_16", "Propose a framework for evaluating universal basic income using utilitarian, Rawlsian, and libertarian perspectives on justice."),
    ("ec10_17", "Construct an economic model to predict the impact of artificial intelligence automation on labor markets across different skill levels."),
]

API_URL = "http://localhost:8000"

def ingest():
    print(f"Starting Harvard Course Ingestion to {API_URL}...")
    
    courses = {
        "theory": CS50,
        "exercise": PHYSICS_15A, # Mapping physics to exercises for variety
        "theory": EC10 
    }
    
    # Flatten all concepts
    all_tasks = []
    for doc_id, text in CS50:
        all_tasks.append((doc_id, text, "theory"))
    for doc_id, text in PHYSICS_15A:
        all_tasks.append((doc_id, text, "exercise"))
    for doc_id, text in EC10:
        all_tasks.append((doc_id, text, "example"))

    success_count = 0
    total = len(all_tasks)

    for i, (doc_id, text, content_type) in enumerate(all_tasks):
        try:
            # Prepare a temporary file to upload
            temp_file = Path(f"temp_{doc_id}.txt")
            temp_file.write_text(text)
            
            with open(temp_file, "rb") as f:
                files = {"file": (f"harvard_{doc_id}.txt", f, "text/plain")}
                params = {"content_type": content_type}
                response = requests.post(f"{API_URL}/upload", files=files, params=params)
                
            if response.status_code == 200:
                success_count += 1
                print(f"[{i+1}/{total}] Successfully ingested: {doc_id}")
            else:
                print(f"[{i+1}/{total}] Failed to ingest {doc_id}: {response.text}")
            
            # Clean up
            temp_file.unlink()
            
        except Exception as e:
            print(f"Error ingesting {doc_id}: {e}")

    print(f"\nIngestion Complete! {success_count}/{total} nodes established in the Resonance Map.")

if __name__ == "__main__":
    ingest()
