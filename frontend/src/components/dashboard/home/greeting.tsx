"use client";

import { useEffect, useState } from "react";
import { useUser } from "@/hooks/use-user";

export default function Greeting() {
  const { user } = useUser();
  const [timeOfDay, setTimeOfDay] = useState<string>();

  useEffect(() => {
    const updateTimeOfDay = () => {
      const h = new Date().getHours();
      if (h < 12) setTimeOfDay("Morning");
      else if (h < 18) setTimeOfDay("Afternoon");
      else setTimeOfDay("Evening");
    };
    updateTimeOfDay();
    const interval = setInterval(updateTimeOfDay, 60 * 60 * 1000);
    return () => clearInterval(interval);
  }, []);

  const name = user?.display_name || user?.username || "";
  return (
    <div className="text-5xl">
      Good {timeOfDay}{name ? `, ${name}` : ""}
    </div>
  );
}
