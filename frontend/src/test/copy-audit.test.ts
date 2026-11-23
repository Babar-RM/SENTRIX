import { describe, expect, it } from 'vitest';
import fs from 'fs';
import path from 'path';

/**
 * Automated UI Copy Audit (SENTRIX Rule 2.4 & Rule 2.5)
 *
 * Assert that:
 * 1. The word "probability" (case-insensitive) NEVER appears in user-facing JSX/TSX
 *    in frontend/src/components or frontend/src/App.tsx.
 * 2. TreeSHAP disclaimer "Key model drivers (statistical associations, not legal proof of fraud)"
 *    is strictly present.
 */

describe('UI Copy Audit (SENTRIX Rules 2.4 & 2.5)', () => {
  const componentsDir = path.resolve(__dirname, '../components');
  const filesToCheck = [
    path.resolve(__dirname, '../App.tsx'),
    ...fs.readdirSync(componentsDir).map((f) => path.join(componentsDir, f)),
  ].filter((f) => f.endsWith('.tsx') || f.endsWith('.ts'));

  it('contains ZERO occurrences of the word "probability" across all user-facing components', () => {
    const probabilityRegex = /\bprobability\b/i;
    const violations: { file: string; line: number; text: string }[] = [];

    for (const filePath of filesToCheck) {
      const content = fs.readFileSync(filePath, 'utf-8');
      const lines = content.split('\n');

      lines.forEach((line, index) => {
        // Exclude comments if any
        if (probabilityRegex.test(line)) {
          violations.push({
            file: path.basename(filePath),
            line: index + 1,
            text: line.trim(),
          });
        }
      });
    }

    expect(
      violations,
      `Found forbidden word "probability" in files: ${JSON.stringify(violations, null, 2)}`
    ).toEqual([]);
  });

  it('includes mandatory TreeSHAP disclaimer in ExplanationDrawer.tsx', () => {
    const drawerPath = path.resolve(componentsDir, 'ExplanationDrawer.tsx');
    const content = fs.readFileSync(drawerPath, 'utf-8');

    expect(content).toContain('Key model drivers (statistical associations, not legal proof of fraud)');
  });

  it('includes mandatory simulation and synthetic drift banners in Navbar.tsx', () => {
    const navbarPath = path.resolve(componentsDir, 'Navbar.tsx');
    const content = fs.readFileSync(navbarPath, 'utf-8');

    expect(content).toContain('Simulation: replayed held-out test transactions');
    expect(content).toContain('Synthetic drift active');
  });
});
