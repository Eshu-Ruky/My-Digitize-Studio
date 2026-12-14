import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  images: {
    // Watermarked previews come from the public Supabase `previews` bucket.
    remotePatterns: [{ protocol: "https", hostname: "*.supabase.co", pathname: "/storage/v1/object/public/**" }],
  },
};

export default nextConfig;
