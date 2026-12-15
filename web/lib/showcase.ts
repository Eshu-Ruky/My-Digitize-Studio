/**
 * Designs shown in the before/after showcase under the home page hero.
 *
 * To add a design:
 * 1. Put the customer-facing artwork in public/showcase/art/ (SVG or PNG).
 * 2. Put the stitch engine's preview, cut out on a transparent background,
 *    in public/showcase/cut/ (PNG).
 * 3. Add an entry below. Only state facts that are true of that file:
 *    no stitch counts or sewing times unless they came from the engine run.
 */
export type ShowcaseDesign = {
  id: string;
  title: string;
  /** Short name used on the thumbnail button. */
  short: string;
  art: { src: string; alt: string };
  stitched: { src: string; alt: string; width: number; height: number };
  /** Fabric the stitched preview sits on. */
  fabric: "twill" | "canvas" | "heather";
  specs: [label: string, value: string][];
  threads: { name: string; hex: string }[];
};

export const SHOWCASE: ShowcaseDesign[] = [
  {
    id: "varsity-u",
    title: "Varsity letter, 3D puff",
    short: "Varsity U",
    art: { src: "/showcase/art/u.svg", alt: "Artwork: a red block letter U, flat vector" },
    stitched: {
      src: "/showcase/cut/puff-satin.png",
      alt: "Stitch preview: the red U in raised satin over foam, with a soft shadow",
      width: 366,
      height: 446,
    },
    fabric: "twill",
    specs: [
      ["Style", "3D puff"],
      ["Stitches", "Satin columns over 3 mm foam"],
      ["Artwork", "Vector file (SVG)"],
    ],
    threads: [{ name: "Red", hex: "#c8102e" }],
  },
  {
    id: "flat-f",
    title: "Block letter, flat fill",
    short: "Flat F",
    art: { src: "/showcase/art/f.svg", alt: "Artwork: a navy block letter F, flat vector" },
    stitched: {
      src: "/showcase/cut/flat-fill.png",
      alt: "Stitch preview: the navy F in flat tatami fill",
      width: 297,
      height: 356,
    },
    fabric: "canvas",
    specs: [
      ["Style", "Standard flat"],
      ["Stitches", "Tatami fill"],
      ["Artwork", "Vector file (SVG)"],
    ],
    threads: [{ name: "Navy", hex: "#1f3a5f" }],
  },
  {
    id: "ace-lettering",
    title: "Team lettering, 3D puff",
    short: "ACE",
    art: { src: "/showcase/art/ace.svg", alt: "Artwork: the word ACE in heavy navy capitals" },
    stitched: {
      src: "/showcase/cut/puff-lettering.png",
      alt: "Stitch preview: ACE in raised navy satin lettering, 20 mm tall",
      width: 574,
      height: 230,
    },
    fabric: "heather",
    specs: [
      ["Style", "3D puff lettering"],
      ["Letter height", "20 mm"],
      ["Artwork", "Typed text, Archivo Black"],
    ],
    threads: [{ name: "Navy", hex: "#1f3a5f" }],
  },
];
