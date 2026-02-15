export const validators = {
  name: (value: string) => value.trim().length >= 2,
  email: (value: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value),
  mobile: (value: string) => /^\d{10}$/.test(value),
  roll: (value: string) => value.trim().length >= 3,
  testLink: (value: string) => {
    try {
      new URL(value);
      return true;
    } catch {
      return false;
    }
  },
};
