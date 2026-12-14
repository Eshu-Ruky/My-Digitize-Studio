import next from "eslint-config-next";

const config = [...next, { ignores: ["lib/generated/**", "public/**"] }];
export default config;
