package gateway;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.google.gson.JsonPrimitive;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Replaces emails, phone numbers and payment card numbers in text. Holds no state, so threads can share it. */
final class Redactor {
  // Every repetition is bounded, so a hostile prompt cannot make matching slow.
  private static final Pattern EMAIL =
      Pattern.compile("[\\w.%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\\.[A-Za-z0-9-]{1,63}){1,5}");
  private static final Pattern CARD = Pattern.compile("(?<![\\d+])\\d(?:[ -]?\\d){12,18}(?!\\d)");
  private static final Pattern PHONE = Pattern.compile("\\+\\d(?:[ -]?\\d){7,14}(?!\\d)");

  private Redactor() {}

  /** Redacts every string value. The JSON is parsed first, so an address written as {@code a\u0040b.com} is found. */
  static String redactJson(String json) {
    return redact(JsonParser.parseString(json)).toString();
  }

  private static JsonElement redact(JsonElement node) {
    if (node.isJsonObject()) {
      JsonObject out = new JsonObject();
      for (Map.Entry<String, JsonElement> e : node.getAsJsonObject().entrySet()) {
        out.add(e.getKey(), redact(e.getValue()));
      }
      return out;
    }
    if (node.isJsonArray()) {
      JsonArray out = new JsonArray();
      node.getAsJsonArray().forEach(item -> out.add(redact(item)));
      return out;
    }
    if (node.isJsonPrimitive() && node.getAsJsonPrimitive().isString()) {
      return new JsonPrimitive(redactText(node.getAsString()));
    }
    return node;
  }

  static String redactText(String text) {
    String out = EMAIL.matcher(text).replaceAll("[email]");
    out = PHONE.matcher(out).replaceAll("[phone]");
    Matcher card = CARD.matcher(out);
    // Order and serial numbers can be as long as a card number. The checksum tells most of them apart.
    return card.replaceAll(m -> passesLuhn(m.group()) ? "[card]" : Matcher.quoteReplacement(m.group()));
  }

  static boolean passesLuhn(String number) {
    int sum = 0;
    boolean twice = false;
    for (int i = number.length() - 1; i >= 0; i--) {
      int d = number.charAt(i) - '0';
      if (d < 0 || d > 9) {
        continue;
      }
      if (twice) {
        d = d > 4 ? 2 * d - 9 : 2 * d;
      }
      sum += d;
      twice = !twice;
    }
    return sum % 10 == 0;
  }
}
