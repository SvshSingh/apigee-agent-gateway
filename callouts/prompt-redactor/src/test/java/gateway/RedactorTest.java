package gateway;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTimeoutPreemptively;

import com.google.gson.JsonParseException;
import java.time.Duration;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.ValueSource;

class RedactorTest {

  @ParameterizedTest
  @CsvSource({
    "Write to asha.k+ops@mail.example.co.in today, Write to [email] today",
    "Call +91 98000 00012 now, Call [phone] now",
    "Call +14155550123., Call [phone].",
    "Card 4111 1111 1111 1111 was used, Card [card] was used",
    "Card 4111-1111-1111-1111, Card [card]",
    "Amex 378282246310005, Amex [card]",
  })
  void removesPersonalData(String text, String expected) {
    assertEquals(expected, Redactor.redactText(text));
  }

  @ParameterizedTest
  @ValueSource(strings = {
    "Move robot r4 to bay 12 at 14:30",
    "Order 4111111111111112 is late",
    "Totals: 1200 1350 990",
    "Use a@b or @here",
    "Costs $5 and C:\\temp",
  })
  void leavesOtherTextAlone(String text) {
    assertEquals(text, Redactor.redactText(text));
  }

  @Test
  void findsEscapedAddressesAndKeepsStructure() {
    assertEquals(
        "{\"contents\":[{\"parts\":[{\"text\":\"[email]\"}]}],\"n\":4111111111111111,\"x\":null}",
        Redactor.redactJson("{\"contents\":[{\"parts\":[{\"text\":\"a\\u0040b.com\"}]}],\"n\":4111111111111111,\"x\":null}"));
  }

  @Test
  void rejectsBrokenJson() {
    assertThrows(JsonParseException.class, () -> Redactor.redactJson("{\"contents\": ["));
  }

  @Test
  void hostileTextIsNotSlow() {
    String text = "a.".repeat(100_000) + "1 ".repeat(100_000) + "+1".repeat(50_000);
    assertTimeoutPreemptively(Duration.ofSeconds(5), () -> Redactor.redactText(text));
  }
}
