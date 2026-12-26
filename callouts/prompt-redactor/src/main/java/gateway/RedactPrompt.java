package gateway;

import com.apigee.flow.execution.ExecutionContext;
import com.apigee.flow.execution.ExecutionResult;
import com.apigee.flow.execution.spi.Execution;
import com.apigee.flow.message.MessageContext;
import com.google.gson.JsonParseException;

/** Apigee policy: removes personal data from a prompt before it is cached or sent to the model. */
public class RedactPrompt implements Execution {

  @Override
  public ExecutionResult execute(MessageContext context, ExecutionContext execution) {
    try {
      context.getMessage().setContent(Redactor.redactJson(context.getMessage().getContent()));
      return ExecutionResult.SUCCESS;
    } catch (JsonParseException | StackOverflowError e) {
      // The proxy answers 400. The prompt is not logged, because it may hold what this policy removes.
      context.setVariable("redact.invalid", true);
      return ExecutionResult.SUCCESS;
    } catch (RuntimeException e) {
      return ExecutionResult.ABORT;
    }
  }
}
