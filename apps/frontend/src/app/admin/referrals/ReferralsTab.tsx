"use client";

import { useEffect, useState, useCallback } from "react";
import {
  adminReferrals,
  type ReferralConfigRow,
  type ReferralPayoutRow,
} from "@/lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { notify } from "@/lib/toast";

export function ReferralsTab({ token }: { token: string }) {
  const [configs, setConfigs] = useState<ReferralConfigRow[]>([]);
  const [payouts, setPayouts] = useState<ReferralPayoutRow[]>([]);
  const [loading, setLoading] = useState(true);

  const loadData = useCallback(async () => {
    try {
      setLoading(true);
      const [confRes, payRes] = await Promise.all([
        adminReferrals.getConfig(token),
        adminReferrals.getPayouts(token),
      ]);
      setConfigs(confRes.configs);
      setPayouts(payRes.payouts);
    } catch (e: unknown) {
      const message = e instanceof Error ? e.message : "Failed to load referrals data";
      notify.error(message);
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleUpdateConfig = async (
    rewardType: string,
    patch: Partial<ReferralConfigRow>,
  ) => {
    try {
      const res = await adminReferrals.updateConfig(token, rewardType, patch);
      setConfigs((prev) =>
        prev.map((c) => (c.reward_type === rewardType ? res.config : c)),
      );
      notify.success("Updated config");
    } catch (e: unknown) {
      const message = e instanceof Error ? e.message : "Failed to update config";
      notify.error(message);
    }
  };

  const handleMarkPaid = async (id: string) => {
    if (!window.confirm("Mark this payout as credited?")) return;
    try {
      await adminReferrals.markPaid(token, id);
      notify.success("Marked as paid");
      void loadData();
    } catch (e: unknown) {
      const message = e instanceof Error ? e.message : "Failed to mark paid";
      notify.error(message);
    }
  };

  if (loading) {
    return <p className="text-sm text-muted-foreground">Loading referrals...</p>;
  }

  return (
    <div className="space-y-8">
      <div>
        <h2 className="text-xl font-semibold tracking-tight">Referrals & Growth Engine</h2>
        <p className="text-sm text-muted-foreground mt-1">
          Manage referral rewards, payouts, and milestones.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Pending Payouts</CardTitle>
          </CardHeader>
          <CardContent>
            {payouts.length === 0 ? (
              <p className="text-sm text-muted-foreground">No pending payouts.</p>
            ) : (
              <table className="w-full text-sm text-left">
                <thead>
                  <tr className="border-b">
                    <th className="py-2">User ID</th>
                    <th className="py-2">Phone</th>
                    <th className="py-2">Amount (ZMW)</th>
                    <th className="py-2 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {payouts.map((p) => (
                    <tr key={p.id}>
                      <td className="py-3 pr-2 text-xs font-mono truncate max-w-[120px]">
                        {p.user_id}
                      </td>
                      <td className="py-3 pr-2">{p.phone || "Unknown"}</td>
                      <td className="py-3 pr-2 font-medium text-emerald-600 dark:text-emerald-400">
                        K{p.amount_ngwee / 100}
                      </td>
                      <td className="py-3 text-right">
                        <Button
                          size="sm"
                          onClick={() => void handleMarkPaid(p.id)}
                          className="bg-emerald-600 hover:bg-emerald-700"
                        >
                          Mark Paid
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Reward Configuration</CardTitle>
          </CardHeader>
          <CardContent>
            <table className="w-full text-sm text-left">
              <thead>
                <tr className="border-b">
                  <th className="py-2">Reward Type</th>
                  <th className="py-2">Required Count</th>
                  <th className="py-2">Reward Value</th>
                  <th className="py-2 text-center">Active</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {configs.map((c) => (
                  <tr key={c.reward_type}>
                    <td className="py-3 pr-2 font-medium capitalize">
                      {c.reward_type.replace("_", " ")}
                    </td>
                    <td className="py-3 pr-2">
                      <Input
                        type="number"
                        min={1}
                        value={c.required_count}
                        className="w-20 min-h-8"
                        onBlur={(e) => {
                          const val = parseInt(e.target.value, 10);
                          if (val && val !== c.required_count) {
                            void handleUpdateConfig(c.reward_type, { required_count: val });
                          }
                        }}
                        onChange={(e) => {
                          const val = parseInt(e.target.value, 10);
                          if (!Number.isNaN(val)) {
                            setConfigs((prev) =>
                              prev.map((x) =>
                                x.reward_type === c.reward_type
                                  ? { ...x, required_count: val }
                                  : x,
                              ),
                            );
                          }
                        }}
                      />
                    </td>
                    <td className="py-3 pr-2">
                      <Input
                        type="number"
                        min={1}
                        value={c.reward_value}
                        className="w-24 min-h-8"
                        onBlur={(e) => {
                          const val = parseInt(e.target.value, 10);
                          if (val && val !== c.reward_value) {
                            void handleUpdateConfig(c.reward_type, { reward_value: val });
                          }
                        }}
                        onChange={(e) => {
                          const val = parseInt(e.target.value, 10);
                          if (!Number.isNaN(val)) {
                            setConfigs((prev) =>
                              prev.map((x) =>
                                x.reward_type === c.reward_type
                                  ? { ...x, reward_value: val }
                                  : x,
                              ),
                            );
                          }
                        }}
                      />
                    </td>
                    <td className="py-3 text-center">
                      <input
                        type="checkbox"
                        checked={c.is_active}
                        onChange={(e) =>
                          void handleUpdateConfig(c.reward_type, { is_active: e.target.checked })
                        }
                        className="h-4 w-4 rounded border-gray-300 text-primary focus:ring-primary"
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
