import os

path = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\web\app\student\page.tsx"

with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# The section appears twice. We'll find the first occurrence and keep everything after it until the end of the second occurrence.
# Actually, it's easier to just find the entire block and replace it with one.

pattern = """              {/* Saved Neural Maps Section */}
              <div className="mt-24 mb-12">
                <h2 className="text-3xl font-headline font-extralight tracking-tighter text-white mb-3">
                  Saved <span className="text-primary font-bold">Neural Maps</span>
                </h2>
                <p className="text-on-surface-variant text-sm font-light tracking-wide opacity-60">Your persistent cross-class synthesized intelligence structures.</p>
              </div>"""

if content.count(pattern) > 1:
    # Split by the pattern
    parts = content.split(pattern)
    # We want parts[0] + pattern + parts[1] (if parts[1] is just whitespace) or similar.
    # It's safer to just rebuild the tail of the component.
    
    # Find the last closing tags
    tail = """          </div>

          <Link href="/student/new-resoroom" className="fixed bottom-12 right-12 w-16 h-16 rounded-2xl bg-primary text-on-primary shadow-[0_0_30px_rgba(76,174,84,0.4)] hover:shadow-[0_0_50px_rgba(76,174,84,0.6)] flex items-center justify-center transition-all duration-300 z-50 group hover:scale-110 active:scale-95">
            <span className="material-symbols-outlined text-3xl group-hover:rotate-90 transition-transform">add</span>
          </Link>
        </main>
      </div>

    </div>
  );
}"""
    
    # Keep up to the first occurrence's end
    first_occ_end = content.find(pattern) + len(pattern)
    # Find the end of the first section's grid
    grid_end = content.find('                })()}', first_occ_end) + len('                })()}')
    # Add the closing div for the grid
    grid_end = content.find('              </div>', grid_end) + len('              </div>')
    
    new_content = content[:grid_end] + tail
    
    with open(path, 'w', encoding='utf-8') as f:
        f.write(new_content)
    print("Fixed duplication in student dashboard.")
else:
    print("No duplication found or pattern mismatch.")
