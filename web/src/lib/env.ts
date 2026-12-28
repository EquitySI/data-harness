/** A setting of this project: DTH_<name>, else its old name DH_<name>, else "". Server side only. */
export const env = (name: string): string => process.env[`DTH_${name}`] || process.env[`DH_${name}`] || "";
