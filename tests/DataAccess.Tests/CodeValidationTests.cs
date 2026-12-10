using Xunit;

public class CodeValidationTests
{
    [Theory]
    [InlineData("4006381333931", true)]
    [InlineData("4006381333932", false)]
    [InlineData("123", false)]
    [InlineData("abcdefghijklA", false)]
    public void ValidatesEan13(string value, bool expected)
    {
        Assert.Equal(expected, CodeValidation.IsValidEan13(value));
    }
}
