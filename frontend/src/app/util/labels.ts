const GENDERS: Record<string, string> = {
  Men: 'Meshkuj',
  Women: 'Femra',
  Unisex: 'Unisex'
};

const TYPES: Record<string, string> = {
  Analog: 'Analoge',
  Digital: 'Digjitale',
  AnalogDigital: 'Analoge dhe digjitale'
};

export const genderLabel = (value: string): string => GENDERS[value] ?? value;
export const typeLabel = (value: string): string => TYPES[value] ?? value;
