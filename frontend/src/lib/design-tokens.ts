/**
 * Design tokens from Linear DESIGN.md (via getdesign.md MCP)
 * Source: https://getdesign.md/linear.app/design-md
 */

export const colors = {
  // Brand & Accent
  primary: '#5e6ad2',
  primaryHover: '#828fff',
  primaryFocus: '#5e69d1',
  brandSecure: '#7a7fad',

  // Semantic
  success: '#27a644',

  // Surface
  canvas: '#010102',
  surface1: '#0f1011',
  surface2: '#141516',
  surface3: '#18191a',
  surface4: '#191a1b',

  // Borders
  hairline: '#23252a',
  hairlineStrong: '#34343a',
  hairlineTertiary: '#3e3e44',

  // Inverse
  inverseCanvas: '#ffffff',
  inverseSurface1: '#f5f6f6',
  inverseSurface2: '#f6f7f7',
  inverseInk: '#000000',

  // Text
  ink: '#f7f8f8',
  inkMuted: '#d0d6e0',
  inkSubtle: '#8a8f98',
  inkTertiary: '#62666d',
} as const;

export const typography = {
  'display-xl': { fontSize: '80px', lineHeight: '1.05', letterSpacing: '-3px', fontWeight: '600' },
  'display-lg': { fontSize: '56px', lineHeight: '1.10', letterSpacing: '-1.8px', fontWeight: '600' },
  'display-md': { fontSize: '40px', lineHeight: '1.15', letterSpacing: '-1px', fontWeight: '600' },
  headline: { fontSize: '28px', lineHeight: '1.20', letterSpacing: '-0.6px', fontWeight: '600' },
  'card-title': { fontSize: '22px', lineHeight: '1.25', letterSpacing: '-0.4px', fontWeight: '500' },
  subhead: { fontSize: '20px', lineHeight: '1.40', letterSpacing: '-0.2px', fontWeight: '400' },
  'body-lg': { fontSize: '18px', lineHeight: '1.50', letterSpacing: '-0.1px', fontWeight: '400' },
  body: { fontSize: '16px', lineHeight: '1.50', letterSpacing: '-0.05px', fontWeight: '400' },
  'body-sm': { fontSize: '14px', lineHeight: '1.50', letterSpacing: '0', fontWeight: '400' },
  caption: { fontSize: '12px', lineHeight: '1.40', letterSpacing: '0', fontWeight: '400' },
  button: { fontSize: '14px', lineHeight: '1.20', letterSpacing: '0', fontWeight: '500' },
  eyebrow: { fontSize: '13px', lineHeight: '1.30', letterSpacing: '0.4px', fontWeight: '500' },
  mono: { fontSize: '13px', lineHeight: '1.50', letterSpacing: '0', fontWeight: '400' },
} as const;

export const spacing = {
  xxs: '4px',
  xs: '8px',
  sm: '12px',
  md: '16px',
  lg: '24px',
  xl: '32px',
  xxl: '48px',
  section: '96px',
} as const;

export const borderRadius = {
  xs: '4px',
  sm: '6px',
  md: '8px',
  lg: '12px',
  xl: '16px',
  xxl: '24px',
  pill: '9999px',
} as const;

export const breakpoints = {
  desktopXL: '1440px',
  desktop: '1280px',
  tablet: '1024px',
  mobileLg: '768px',
  mobile: '480px',
} as const;
