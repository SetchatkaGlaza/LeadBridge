import { CheckCircle2, CornerUpLeft, MousePointerClick, PlugZap, Send } from "lucide-react";
import { Link } from "react-router";
import TelegramPhone from "../components/TelegramPhone";
import { useSystem } from "./Layout";
import { Card, PageHead } from "./ui";

export default function TelegramPage() {
  const { system } = useSystem();
  const real = system?.telegram === "real";
  return (
    <>
      <PageHead title="Telegram менеджера" sub="Лента уведомлений бота. Кнопки и ответы здесь работают так же, как в настоящем Telegram" />
      <div className="grid gap-6 lg:grid-cols-[440px_1fr]">
        <TelegramPhone source="admin" height="h-[720px]" />
        <div className="space-y-4">
          <Card className={`flex items-start gap-3 p-5 ${real ? "" : "bg-amber-50/60"}`}>
            {real ? <CheckCircle2 className="size-6 flex-none text-emerald-500" /> : <PlugZap className="size-6 flex-none text-amber-500" />}
            <div className="text-sm">
              <div className="font-extrabold">{real ? "Бот подключён: уведомления уходят в Telegram" : "Бот не подключён: уведомления копятся в этой ленте"}</div>
              <p className="mt-1 text-muted">{real ? "Лента - копия того, что получил менеджер. Ответить можно и отсюда, и из Telegram." : "Создайте бота в @BotFather и укажите токен и chat_id в разделе «Подключения» - 2 минуты."}</p>
              {!real && <Link to="/admin/integrations" className="mt-2 inline-block font-bold text-brand">Подключить бота →</Link>}
            </div>
          </Card>
          <Card className="p-5">
            <h3 className="font-extrabold">Как менеджер работает с заявкой</h3>
            <div className="mt-4 space-y-4 text-sm">
              <Step icon={Send} t="Карточка заявки" d="Тип обращения и уверенность, товар и цена, имя и телефон, сводка «что хочет клиент и что уточнить», черновик ответа." />
              <Step icon={MousePointerClick} t="Одна кнопка" d="«Отправить черновик» - готовый ответ уходит покупателю в Авито. «Беру в работу» и «Спам» меняют статус лида в Битрикс24." />
              <Step icon={CornerUpLeft} t="Ответ через Reply" d="Менеджер отвечает на карточку как на обычное сообщение - текст уходит в нужный чат Авито. Номер чата искать не нужно." />
            </div>
          </Card>
          <Card className="p-5 text-sm">
            <h3 className="font-extrabold">Команды бота</h3>
            <div className="mt-3 grid gap-2 sm:grid-cols-3">
              {[["/start", "проверка и ваш chat_id"], ["/stats", "заявки за 24 часа"], ["/help", "как отвечать клиентам"]].map(([c, d]) => (
                <div key={c} className="rounded-xl bg-slate-50 p-3"><code className="font-bold text-brand">{c}</code><div className="text-xs text-muted">{d}</div></div>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}

function Step({ icon: Icon, t, d }: { icon: any; t: string; d: string }) {
  return (
    <div className="flex gap-3">
      <span className="grid size-9 flex-none place-items-center rounded-xl bg-sky-50 text-sky-600"><Icon className="size-4" /></span>
      <div><div className="font-bold">{t}</div><div className="text-muted">{d}</div></div>
    </div>
  );
}
