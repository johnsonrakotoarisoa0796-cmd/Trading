// Trading AI Bridge v0.1.0 — DEMO-only data collection.
// No OrderSend, PositionOpen, order modification or closing functions exist.
#property strict
#property version "001.000"
#property description "DEMO-only HTTPS data bridge; orders are not implemented"

input string InpApiBaseUrl = "https://YOUR-API-HOST";
input string InpBridgeKey = "REPLACE_WITH_LONG_RANDOM_SECRET";
input int InpTimerSeconds = 60;
input int InpBarsToSend = 120;

datetime last_sent_bar = 0;

string TrimSlash(const string value)
{
   string result = value;
   while(StringLen(result) > 0 && StringGetCharacter(result, StringLen(result)-1) == '/')
      result = StringSubstr(result, 0, StringLen(result)-1);
   return result;
}

string JsonEscape(const string value)
{
   string result = value;
   StringReplace(result, "\\", "\\\\");
   StringReplace(result, "\"", "\\\"");
   return result;
}

bool PostJson(const string path, const string body)
{
   string url = TrimSlash(InpApiBaseUrl) + path;
   string headers = "Content-Type: application/json\r\nX-Bridge-Key: " + InpBridgeKey + "\r\n";
   char data[], response[];
   string response_headers;
   int copied = StringToCharArray(body, data, 0, WHOLE_ARRAY, CP_UTF8);
   if(copied <= 1) return false;
   ArrayResize(data, copied-1);
   ResetLastError();
   int code = WebRequest("POST", url, headers, 7000, data, response, response_headers);
   if(code < 200 || code >= 300)
   {
      PrintFormat("TradingAI API request failed: HTTP=%d, error=%d", code, GetLastError());
      return false;
   }
   return true;
}

bool IsDemoAccount()
{
   return ((ENUM_ACCOUNT_TRADE_MODE)AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO);
}

bool SendHeartbeat()
{
   string body = StringFormat(
      "{\"symbol\":\"%s\",\"account_mode\":\"demo\",\"server\":\"%s\",\"balance\":%.2f,\"equity\":%.2f}",
      JsonEscape(_Symbol), JsonEscape(AccountInfoString(ACCOUNT_SERVER)),
      AccountInfoDouble(ACCOUNT_BALANCE), AccountInfoDouble(ACCOUNT_EQUITY)
   );
   return PostJson("/v1/bridge/heartbeat", body);
}

bool SendClosedCandles()
{
   MqlRates rates[];
   ArraySetAsSeries(rates, false);
   int copied = CopyRates(_Symbol, PERIOD_M15, 1, InpBarsToSend, rates);
   if(copied < 30)
   {
      PrintFormat("Insufficient M15 history for %s: %d bars", _Symbol, copied);
      return false;
   }
   string body = "{\"symbol\":\"" + JsonEscape(_Symbol) + "\",\"timeframe\":\"M15\",\"candles\":[";
   for(int i=0; i<copied; i++)
   {
      if(i > 0) body += ",";
      body += StringFormat(
         "{\"time\":%I64d,\"open\":%.10f,\"high\":%.10f,\"low\":%.10f,\"close\":%.10f,\"volume\":%.0f}",
         (long)rates[i].time, rates[i].open, rates[i].high, rates[i].low,
         rates[i].close, (double)rates[i].tick_volume
      );
   }
   body += "]}";
   if(!PostJson("/v1/market/candles", body)) return false;
   last_sent_bar = rates[copied-1].time;
   return true;
}

int OnInit()
{
   if(!IsDemoAccount())
   {
      Print("SAFETY STOP: MetaQuotes-Demo or another DEMO account is required.");
      return INIT_FAILED;
   }
   if(StringFind(InpApiBaseUrl, "https://") != 0)
   {
      Print("SAFETY STOP: HTTPS API URL is required.");
      return INIT_PARAMETERS_INCORRECT;
   }
   if(StringLen(InpBridgeKey) < 32 || StringFind(InpBridgeKey, "REPLACE_") == 0)
   {
      Print("SAFETY STOP: set a unique bridge secret of at least 32 characters.");
      return INIT_PARAMETERS_INCORRECT;
   }
   EventSetTimer(MathMax(15, InpTimerSeconds));
   PrintFormat("Trading AI bridge initialized in DEMO observation mode for %s. Orders are disabled.", _Symbol);
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   EventKillTimer();
}

void OnTimer()
{
   if(!IsDemoAccount())
   {
      Print("SAFETY STOP: account mode changed; bridge timer stopped.");
      EventKillTimer();
      return;
   }
   SendHeartbeat();
   datetime latest_closed_bar = iTime(_Symbol, PERIOD_M15, 1);
   if(latest_closed_bar > 0 && latest_closed_bar != last_sent_bar)
      SendClosedCandles();
}
